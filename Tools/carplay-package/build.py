#!/usr/bin/env python3
"""Build a HMI+ 1.3 package with the CarPlay cluster map.

Upstream has published the 1.3 sources but no 1.3 package. The official 1.21 USB53 release supplies everything
that has no public source: installer, native Android Auto parts, patched supplier classes and artwork. Every HMI+
class and text comes from this checkout. See README.md for the inputs."""
import argparse
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[:0] = [str(HERE), str(REPO / 'Tools/hmi-oncar')]
sys.dont_write_bytecode = True
from classrefs import info  # noqa: E402
import i18n_tools  # noqa: E402
import module_tools  # noqa: E402

RELEASE_SHA256 = 'a3f914cc1c78204bd4d1d320436537d2d4cbf549f26b35f275c20b9c645116b1'
OFFICIAL, NAME, SEQUENCE = '20261214-usb53-v1-21-beta', '20261227-v1-3-carplay-cp2', 2026122702
STATUS, TITLE = 'HMI+ 1.3 development + CarPlay cp2 (unofficial)', 'HMI+ 1.3 + CarPlay cluster (unofficial fork build)'
WORKER = REPO / 'Tools/moi3-carplay-cluster'
CLUSTER, HMI, MODULES = 'HMI+/system/cluster/', 'HMI+/system/hmi/', 'HMI+/system/hmi/modules/'
RUNTIME = 'Tools/hmi-local/overlay/performance'
# Module -> name prefixes of its new classes and the folder that owns its texts.
REBUILT = {
    'tile-runtime': (('moi3/performance/',), RUNTIME + '/resources'),
    'tile-extender': (('moi3/desktop/', 'de/vw/mib/appadapter/seat/lib/constants/HomeScreenConstants',
                       'de/vw/mib/appadapter/seat_menubar/constants/ScreenAreaTile'), None),
    'datamonitor': (('moi3/datamonitor/',), None),
    'sportmonitor': (('moi3/sportmonitor/',), 'Tools/hmi-performance-monitor/resources'),
    'offroadmonitor': (('moi3/offroadmonitor/',), 'Tools/hmi-offroad-monitor/resources'),
    'ambient-rgb': (('moi3/ambient/', 'de/vw/mib/appadapter/testmode/ColorPresentationModelApiServiceImpl'), 'Tools/hmi-ambient-rgb/resources'),
    'expert-settings': (('moi3/expert/',), None),
    'lifecycle-sound': (('moi3/sound/',), 'Tools/hmi-sound/resources'),
}
# New in 1.3. Its tile manifest and icon belong to tile-runtime, like those of the other tiles.
LAUNCH, LAUNCH_CLASS, AFTER = 'launch-timer', 'moi3/features/LaunchTimerModule', 'signal-scope'
ICONS = {'moi3/performance/icons/launchtimer.png': RUNTIME + '/assets/launchtimer.png'}
# Classes of 1.21 that the 1.3 sources no longer contain.
RETIRED = {'moi3/performance/PictureFramePage$Photo', 'moi3/performance/PictureFramePage$Request',
           'moi3/performance/ShiftLightUI$Scale', 'moi3/datamonitor/RsiVehicleDecoder$1'}
CLUSTER_NEW = ('carplay-supervisor', 'carplay-sender', 'carplay-receiver.so', 'activate.py', 'boot-register-map.sh')
EXPECTED_CHANGES = {'CHANGELOG.md', 'START_HERE.html', 'HMI+/package.json', 'HMI+/installer/engine.py',
                    CLUSTER + 'SHA256SUMS', CLUSTER + 'boot-register.sh', HMI + 'manifest.json', HMI + 'modules.properties',
                    *(MODULES + name + '.jar' for name in REBUILT)}
NOTICES = 'THIRD_PARTY_NOTICES.txt'
OBJECT = {'getClass', 'hashCode', 'toString', 'equals', 'clone', 'notify', 'notifyAll', 'wait'}
EXPECTED_NEW = {CLUSTER + name for name in CLUSTER_NEW} | {MODULES + LAUNCH + '.jar', NOTICES}
THIRD_PARTY = {
    'curl-7.61.0.tar.gz': '64141f0db4945268a21b490d58806b97c615d3d0c75bf8c335bbe0efd13b45b5',
    'json-c-0.12.tar.gz': '000c01b2b3f82dcb4261751eb71f1b084404fb7d6a282f06074d3c17078b9f3f',
}


def fail(message):
    raise SystemExit('BUILD FAILED: ' + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def once(text, old, new, what):
    if text.count(old) != 1:
        fail(f'{what}: expected one match, found {text.count(old)}')
    return text.replace(old, new)


def run(*command):
    result = subprocess.run([str(part) for part in command], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        fail(' '.join(map(str, command[:4])) + '\n' + result.stdout + result.stderr)
    return result.stdout + result.stderr


def elf(data):
    """Return (needed, imported symbol versions, exported names, defined undefined names) of an AArch64 file."""
    if data[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', data, 18)[0] != 183:
        fail('not a 64-bit little-endian AArch64 ELF')
    shoff, = struct.unpack_from('<Q', data, 0x28)
    size, count, _ = struct.unpack_from('<HHH', data, 0x3a)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * size) for i in range(count)]
    text = lambda table, at: data[sections[table][4] + at:data.index(b'\0', sections[table][4] + at)].decode()
    needed, versions, exported, undefined = [], set(), {}, set()
    for _, kind, _, _, offset, length, link, extra, _, _ in sections:
        if kind == 6:
            for at in range(offset, offset + length, 16):
                tag, value = struct.unpack_from('<QQ', data, at)
                if tag == 1:
                    needed.append(text(link, value))
        elif kind == 0x6ffffffe:
            at = offset
            for _ in range(extra):
                _, entries, _, aux, following = struct.unpack_from('<HHIII', data, at)
                inner = at + aux
                for _ in range(entries):
                    _, _, _, name, step = struct.unpack_from('<IHHII', data, inner)
                    versions.add(text(link, name))
                    inner += step
                at += following
        elif kind == 11:
            for at in range(offset + 24, offset + length, 24):
                name, _, _, index, value, _ = struct.unpack_from('<IBBHQQ', data, at)
                if index:
                    exported[text(link, name)] = value
                else:
                    undefined.add(text(link, name))
    return needed, versions, exported, undefined


def static_libraries(zig, sources, work, target):
    """Build an HTTP-only libcurl and json-c into the supervisor.

    Upstream links the head unit's copies, which it verified on MU1940 and MU1988 only."""
    for name, value in THIRD_PARTY.items():
        if sha((sources / name).read_bytes()) != value:
            fail(name + ': wrong checksum')
        with tarfile.open(sources / name) as archive:
            archive.extractall(work / 'src', filter='data')
    curl, json_c, include = work / 'src/curl-7.61.0', work / 'src/json-c-0.12', work / 'include'
    (include / 'json-c').mkdir(parents=True)
    for header in [*json_c.glob('*.h'), HERE / 'native/json_config.h']:
        (include / 'json-c' / header.name).write_bytes(header.read_bytes())
    (json_c / 'config.h').write_bytes((HERE / 'native/json_c_config.h').read_bytes())
    (json_c / 'json_config.h').write_bytes((HERE / 'native/json_config.h').read_bytes())
    (curl / 'lib/curl_config.h').write_bytes((HERE / 'native/curl_config.h').read_bytes())
    common = [*target, '-O2', '-w', '-g0', '-fno-sanitize=undefined', '-ffunction-sections', '-fdata-sections', '-DHAVE_CONFIG_H']
    objects = []
    for label, folder, files, flags in (
            ('curl', curl, sorted([*curl.glob('lib/*.c'), *curl.glob('lib/vauth/*.c'), *curl.glob('lib/vtls/*.c')]),
             ['-DBUILDING_LIBCURL', '-DCURL_STATICLIB', '-I', curl / 'include', '-I', curl / 'lib']),
            ('json', json_c, [json_c / (n + '.c') for n in ('arraylist', 'debug', 'json_c_version', 'json_object', 'json_object_iterator',
                                                           'json_tokener', 'json_util', 'linkhash', 'printbuf', 'random_seed')], ['-I', json_c])):
        def compile_one(source):
            target_file = work / f'{label}-{source.parent.name}-{source.stem}.o'
            run(zig, 'cc', *common, *flags, '-c', '-o', target_file, source)
            return target_file
        with ThreadPoolExecutor(6) as pool:
            objects += pool.map(compile_one, files)
    return ['-DCURL_STATICLIB', '-I', include, '-I', curl / 'include'], objects


def native(zig, sources, work):
    """Cross-compile the worker for the head unit's glibc 2.23."""
    target = ['-target', 'aarch64-linux-gnu.2.23']
    flags = target + ['-O2', '-Wall', '-Wextra', '-std=gnu11', '-fno-sanitize=undefined', '-g0', '-s', '-Wl,--gc-sections']
    include, objects = static_libraries(zig, sources, work, target)
    jobs = {
        'carplay-receiver.so': ['-fPIC', '-fvisibility=hidden', '-shared', '-Wl,-z,defs', WORKER / 'receiver.c', '-ldl'],
        'carplay-sender': [WORKER / 'sender.c'],
        'carplay-supervisor': [*include, *(WORKER / name for name in ('supervisor.c', 'handover.c', 'wheel.c', 'rsi.c')), *objects],
    }
    expected = {'carplay-receiver.so': {'libdl.so.2', 'libc.so.6'}, 'carplay-sender': {'libc.so.6'}, 'carplay-supervisor': {'libc.so.6'}}
    result = {}
    for name, arguments in jobs.items():
        run(zig, 'cc', *flags, '-o', work / name, *arguments)
        data = (work / name).read_bytes()
        needed, versions, exported, _ = elf(data)
        if not expected[name] - {'libdl.so.2'} <= set(needed) <= expected[name] | {'libdl.so.2', 'libpthread.so.0', 'ld-linux-aarch64.so.1'}:
            fail(f'{name}: unexpected libraries {needed}')
        newest = max(tuple(map(int, v[6:].split('.'))) for v in versions if v.startswith('GLIBC_'))
        if newest > (2, 23) or any(not v.startswith('GLIBC_') for v in versions):
            fail(f'{name}: needs {versions}')
        if name.endswith('.so') and not {'AirPlayInfoArrayAddScreenDisplay', 'AirPlayReceiverSessionSetup', 'AirPlayCopyServerInfo'} <= set(exported):
            fail('receiver exports are missing')
        for word in {os.environ.get('USERNAME', ''), os.environ.get('USER', ''), str(REPO), REPO.as_posix()} - {''}:
            if len(word) > 3 and word.encode() in data:
                fail(f'{name}: contains a local path')
        print(f'  {name}: {len(data)} bytes, {sorted(needed)}, glibc <= {".".join(map(str, newest))}')
        result[name] = data
    return result


def members(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist() if not name.endswith('/')}


class Supplier:
    """Class files of the head unit's own JARs, parsed only when something refers to them."""

    def __init__(self, folder, main_sha256):
        jars = sorted(folder.glob('*.jar'))
        if not any(sha(path.read_bytes()) == main_sha256 for path in jars):
            fail(f'{folder}: no JAR with SHA-256 {main_sha256}, the main HMI JAR of software 1988 and 1989')
        self.jars, self.known = [path for path in jars if not path.name.startswith('MIBTestDebug')], {}
        self.archives = [zipfile.ZipFile(path) for path in self.jars]
        self.index = {}
        for archive in self.archives:
            for name in archive.namelist():
                if name.endswith('.class'):
                    self.index.setdefault(name[:-6], archive)

    def get(self, name):
        if name not in self.known:
            archive = self.index.get(name)
            self.known[name] = info(archive.read(name + '.class')) if archive else None
        return self.known[name]


def java(javac, modules, loader, supplier, work):
    """Compile all 1.3 sources and return the new class files of every rebuilt module."""
    classes, jars = work / 'classes', work / 'jars'
    classes.mkdir()
    jars.mkdir()
    for name, data in {**modules, 'loader': loader}.items():
        (jars / (name + '.jar')).write_bytes(data)
    sources = sorted(path.as_posix() for path in REPO.glob('Tools/**/*.java') if '/src/' in path.as_posix())
    listing = work / 'sources.txt'
    listing.write_text(''.join(f'"{path}"\n' for path in sources), encoding='utf-8')
    path = os.pathsep.join(map(str, [*sorted(jars.glob('*.jar')), *supplier.jars]))
    run(javac, '--release', '8', '-Xlint:-options', '-encoding', 'UTF-8', '-proc:none', '-implicit:none',
        '-cp', path, '-d', classes, '@' + str(listing))
    fresh = {p.relative_to(classes).as_posix()[:-6]: p.read_bytes() for p in classes.rglob('*.class')}
    shipped = {name: {n[:-6]: d for n, d in members(data).items() if n.endswith('.class')} for name, data in {**modules, 'loader': loader}.items()}
    result, left = {}, dict(fresh)
    for module, (prefixes, _) in REBUILT.items():
        families = {name.split('$')[0] for name in shipped[module]}
        own = {name: left.pop(name) for name in list(left) if name.startswith(prefixes) or name.split('$')[0] in families}
        # Patched supplier classes have no public source. Their 1.21 version stays.
        kept = {name: data for name, data in shipped[module].items() if name not in own and name not in RETIRED}
        if any(name.startswith('moi3/') for name in kept):
            fail(f'{module}: no source for {sorted(name for name in kept if name.startswith("moi3/"))}')
        result[module] = {**kept, **own}
    result[LAUNCH] = {LAUNCH_CLASS: left.pop(LAUNCH_CLASS)}
    for module, old in shipped.items():
        if module not in REBUILT:
            for name, data in old.items():
                was, now = info(data), info(left.pop(name))
                if was['members'] != now['members'] or was['refs'] != now['refs']:
                    fail(f'{module}: {name} changed in 1.3, rebuild this module')
    if left:
        fail(f'classes without a module: {sorted(left)}')
    check_references({**{n: d for old in shipped.values() for n, d in old.items() if n not in RETIRED},
                      **{n: d for new in result.values() for n, d in new.items()}}, supplier)
    print(f'  {len(sources)} sources, {len(fresh)} classes')
    return result


def check_references(classes, supplier):
    """Every reference between HMI+, the patched supplier classes and the head unit must resolve."""
    merged = {name: info(data) for name, data in classes.items()}
    platform = ('java/', 'javax/', '[')

    def ancestors(name):
        todo, seen = [name], []
        while todo:
            at = todo.pop(0)
            if at and at not in seen:
                seen.append(at)
                entry = merged.get(at) or supplier.get(at)
                if entry:
                    todo += [entry['super'], *entry['interfaces']]
        return seen
    broken = set()
    for name, entry in merged.items():
        for owner, kind, member, descriptor, static in entry['refs']:
            if owner.startswith(platform):
                continue
            line = ancestors(owner)
            entries = [e for e in (merged.get(at) or supplier.get(at) for at in line) if e]
            if not entries:
                broken.add(f'{name} -> {owner}')
            elif kind != 'T' and not any((k == 'F') == (kind == 'F') and (n, d, bool(access & 8)) == (member, descriptor, static)
                                         for e in entries for k, access, n, d in e['members']):
                # javac compiled against the Java 8 API, so an inherited platform member is proven.
                if not any(at.startswith(platform) and (at != 'java/lang/Object' or member in OBJECT) for at in line) and \
                        not (member in OBJECT and kind != 'F'):
                    broken.add(f'{name} -> {owner}.{member}{descriptor}')
    if broken:
        fail('unresolved references:\n  ' + '\n  '.join(sorted(broken)))
    print(f'  {len(merged)} classes in the package, every reference resolves')


def text_file(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


def module_jars(modules, classes):
    """Return the new module JARs. Everything except classes and texts stays as shipped."""
    result = {}
    for module, (_, resources) in REBUILT.items():
        files = {name: data for name, data in members(modules[module]).items() if not name.endswith('.class')}
        shipped = set(files)
        if resources:
            root = REPO / resources
            fresh = {p.relative_to(root).as_posix(): text_file(p) for p in root.rglob('*') if p.is_file()}
            for name, data in fresh.items():
                same = name in shipped and data == files[name].replace(b'\r\n', b'\n')
                if name in shipped and not same and '/i18n/' not in name:
                    fail(f'{module}: {name} differs from its source')
                if not same:
                    files[name] = data.replace(b'\n', b'\r\n') if name.endswith('.MF') else data
            module_name = next(name.split('/')[1] for name in fresh if '/i18n/' in name)
            i18n_tools.translations(root.parent, module_name)
        if module == 'tile-runtime':
            files.update({name: (REPO / source).read_bytes() for name, source in ICONS.items()})
            for path in (REPO / RUNTIME / 'assets').glob('*.png'):
                if files['moi3/performance/icons/' + path.name] != path.read_bytes():
                    fail(path.name + ': the shipped icon differs from its source')
        result[module] = pack({**files, **{name + '.class': data for name, data in classes[module].items()}})
    manifest = module_tools.attributes(members(modules[AFTER])['META-INF/MANIFEST.MF'])
    manifest.update({'Moi3-Module-Id': LAUNCH, 'Moi3-Module-Class': LAUNCH_CLASS.replace('/', '.')})
    result[LAUNCH] = pack({'META-INF/MANIFEST.MF': module_tools.manifest(manifest).encode(), LAUNCH_CLASS + '.class': classes[LAUNCH][LAUNCH_CLASS]})
    return result


def pack(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        for name in sorted(files):
            module_tools.add(archive, name, files[name])
    return output.getvalue()


def patch_engine(text):
    """The release ships this file with CRLF line ends. Keep them."""
    lines = text.replace('\r\n', '\n')
    if lines.replace('\n', '\r\n') != text:
        fail('engine.py: mixed line ends')
    return patch_engine_text(lines).replace('\n', '\r\n')


def patch_engine_text(text):
    text = once(text, "elif base in ('cluster-live-guarded', 'cluster-settings-validator'):",
                "elif base in ('cluster-live-guarded', 'cluster-settings-validator', 'carplay-supervisor', 'carplay-sender'):", 'engine labels')
    text = once(text, "self.p('/run/hmiplus/boot-health.gate'), self.p('/run/hmiplus/boot-health.log')]",
                "self.p('/run/hmiplus/boot-health.gate'), self.p('/run/hmiplus/boot-health.log'),\n"
                "                    self.p('/run/hmiplus-carplay/sender.state'), self.p('/run/hmiplus-carplay.log'),\n"
                "                    self.p('/run/hmiplus-carplay.log.first'), self.p('/run/hmiplus-carplay-receiver/receiver.log'),\n"
                "                    self.p('/vw/moi3-hmi-trial/map-selection.ini'),\n"
                "                    self.p('/vw/moi3-hmi-trial/map-sources.ini'), self.p('/vw/moi3-hmi-trial/carplay.ini')]", 'engine diagnostics')
    return once(text, "        return self.emit('complete', 'HMI+ diagnostics saved to USB', message_id='diagnostics')\n",
                "        # State of the CarPlay cluster map, only read. A failing command must not fail the export.\n"
                "        rsi = ['curl', '-g', '-sS', '-m', '3', 'http://[::1]:49600/displaymanagement/']\n"
                "        for name, command in (\n"
                "                ('carplay-services.txt', ['systemctl', 'show', 'hmiplus-carplay-cluster.service', 'carplay.service', '-p',\n"
                "                                          'Id,ActiveState,SubState,MainPID,ExecMainCode,ExecMainStatus,FailureAction']),\n"
                "                ('display-displays.json', rsi[:-1]+[rsi[-1]+'displays']),\n"
                "                ('display-streams.json', rsi[:-1]+[rsi[-1]+'streamParameters']),\n"
                "                ('display-surfaces.json', rsi[:-1]+[rsi[-1]+'renderingSurfaces']),\n"
                "                ('udp6.txt', ['cat', '/proc/net/udp6']),\n"
                "                ('carplay-smack.txt', ['sh', '-c', \"dmesg | grep -a 'lsm=SMACK' | grep -aE 'carplay|hmiplus' | tail -n 200\"])):\n"
                "            try:\n"
                "                atomic(os.path.join(output, name), (self.runner(command, timeout=8) or '')[-512*1024:])\n"
                "            except (Stop, IOError, OSError, ValueError) as error:\n"
                "                try:\n"
                "                    atomic(os.path.join(output, name), 'Not available: %r\\n' % (error.args,))\n"
                "                except (Stop, IOError, OSError, ValueError):\n"
                "                    pass\n"
                "        return self.emit('complete', 'HMI+ diagnostics saved to USB', message_id='diagnostics')\n", 'engine state')


def like(sample, text):
    """Encode text with the line ends of an existing file."""
    return text.replace('\n', '\r\n' if b'\r\n' in sample else '\n').encode()


def assemble(files, binaries, jars, notes):
    """Return the complete new file map."""
    files = dict(files)
    files[CLUSTER + 'boot-register-map.sh'] = files[CLUSTER + 'boot-register.sh']
    for name in ('boot-register.sh', 'activate.py'):
        files[CLUSTER + name] = text_file(WORKER / name)
    for name, data in binaries.items():
        files[CLUSTER + name] = data
    listing = {name[len(CLUSTER):]: sha(data) for name, data in files.items() if name.startswith(CLUSTER) and not name.endswith('/SHA256SUMS')}
    files[CLUSTER + 'SHA256SUMS'] = ''.join(f'{value}  {name}\n' for name, value in sorted(listing.items())).encode()
    for name, data in jars.items():
        files[MODULES + name + '.jar'] = data
    manifest = json.loads(files[HMI + 'manifest.json'])
    order = [module['id'] for module in manifest['modules']]
    manifest['modules'].insert(order.index(AFTER) + 1, dict(
        id=LAUNCH, jar=f'modules/{LAUNCH}.jar', entry=LAUNCH_CLASS.replace('/', '.'), sha256='', overrides=[], requires=['tile-runtime']))
    for module in manifest['modules']:
        module['sha256'] = sha(files[HMI + module['jar']])
    lines = ['format=1', 'modules=' + ','.join(module['id'] for module in manifest['modules'])]
    for module in manifest['modules']:
        lines += [f'{module["id"]}.jar={module["jar"]}', f'{module["id"]}.sha256={module["sha256"]}']
    files[HMI + 'modules.properties'] = ('\n'.join(lines) + '\n').encode()
    manifest.update(config_sha256=sha(files[HMI + 'modules.properties']), release=NAME, status=STATUS)
    files[HMI + 'manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    files['HMI+/installer/engine.py'] = patch_engine(files['HMI+/installer/engine.py'].decode()).encode()
    package = json.loads(files['HMI+/package.json'])
    if package['release'] != OFFICIAL or package['sequence'] >= SEQUENCE or package['module_ids'] != order:
        fail('unexpected base release')
    package.update(release=NAME, base=OFFICIAL, sequence=SEQUENCE, module_ids=[module['id'] for module in manifest['modules']])
    for name in EXPECTED_NEW - {NOTICES}:
        package['files'][name[5:]] = ''
    package['files'] = {name: sha(files['HMI+/' + name]) for name in sorted(package['files'])}
    files['HMI+/package.json'] = (json.dumps(package, indent=2) + '\n').encode()
    files['CHANGELOG.md'] = like(files['CHANGELOG.md'], notes[0]) + files['CHANGELOG.md']
    files[NOTICES] = text_file(HERE / NOTICES)
    start = files['START_HERE.html'].decode()
    start = once(start, '<title>HMI+ 1.21 Beta</title>', f'<title>{TITLE}</title>', 'START_HERE title')
    start = once(start, '<h1>HMI+ 1.21 Beta</h1>', like(start.encode(), f'<h1>{TITLE}</h1>\n' + notes[1].rstrip('\n')).decode(), 'START_HERE heading')
    files['START_HERE.html'] = start.encode()
    return files


def verify(path, original, expected):
    """Reopen the written package and check it like the installer and the release tools do."""
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as folder:
        if archive.testzip():
            fail('damaged ZIP')
        files = {i.filename: archive.read(i) for i in archive.infolist()}
        if files != expected:
            fail('written files differ')
        changed = {name for name in original if files.get(name) != original[name]}
        if changed != EXPECTED_CHANGES or set(files) - set(original) != EXPECTED_NEW:
            fail(f'unexpected difference to the release: {changed ^ EXPECTED_CHANGES} {set(files) - set(original) ^ EXPECTED_NEW}')
        for name, data in files.items():
            if name.startswith('HMI+/system/hmi/'):
                target = Path(folder) / name[len('HMI+/system/hmi/'):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        module_tools.validate_release(folder)
    package = json.loads(files['HMI+/package.json'])
    if any(sha(files['HMI+/' + name]) != value for name, value in package['files'].items()):
        fail('package inventory differs')
    if not re.fullmatch('[A-Za-z0-9-]{1,50}', package['release']):
        fail('release name')
    listed = {'HMI+/' + name for name in package['files']}
    unlisted = {name for name in files if name.startswith('HMI+/')} - listed
    if unlisted != {'HMI+/' + n for n in ('action.txt', 'esd/README.txt', 'modules/README.txt', 'package.json', 'result.txt')}:
        fail(f'unlisted files {unlisted}')
    compile(files['HMI+/installer/engine.py'].decode(), 'engine.py', 'exec')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release-zip', type=Path, required=True)
    parser.add_argument('--zig', required=True, help='zig 0.13.0')
    parser.add_argument('--javac', default='javac', help='JDK 9 or later')
    parser.add_argument('--sources', type=Path, required=True, help='folder with ' + ' and '.join(THIRD_PARTY))
    parser.add_argument('--supplier', type=Path, required=True, help='folder with the HMI JARs of your own head unit, only read')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    raw = args.release_zip.read_bytes()
    if sha(raw) != RELEASE_SHA256:
        fail('this is not the official USB53 ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        items = archive.infolist()
        original = {i.filename: archive.read(i) for i in items}
    manifest = json.loads(original[HMI + 'manifest.json'])
    modules = {module['id']: original[HMI + module['jar']] for module in manifest['modules']}
    with tempfile.TemporaryDirectory(prefix='carplay-package-') as folder:
        work = Path(folder)
        (work / 'native').mkdir()
        with ThreadPoolExecutor(2) as pool:
            worker = pool.submit(native, args.zig, args.sources, work / 'native')
            classes = java(args.javac, modules, original[HMI + 'loader.jar'], Supplier(args.supplier, manifest['main_jar_sha256']), work)
            binaries = worker.result()
    notes = [(HERE / name).read_text(encoding='utf-8') for name in ('CHANGELOG-entry.md', 'START_HERE-entry.html')]
    files = assemble(original, binaries, module_jars(modules, classes), notes)
    # Keep every original entry's metadata. New files are appended like the release writes its own.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for item in items:
            entry = zipfile.ZipInfo(item.filename, item.date_time)
            entry.compress_type, entry.external_attr, entry.create_system = item.compress_type, item.external_attr, item.create_system
            archive.writestr(entry, files[item.filename])
        for name in sorted(EXPECTED_NEW):
            module_tools.add(archive, name, files[name])
    verify(args.out, original, files)
    print(f'{args.out.name}  {args.out.stat().st_size} bytes\nSHA-256 {sha(args.out.read_bytes())}')


if __name__ == '__main__':
    main()
