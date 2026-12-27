#!/usr/bin/env python3
"""Build the CarPlay cluster and hybrid tile package from the official HMI+ 1.21 USB53 release.

Everything that is not listed in EXPECTED_CHANGES stays byte-identical to the release.
See README.md for the inputs."""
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
import module_tools  # noqa: E402

RELEASE_SHA256 = 'a3f914cc1c78204bd4d1d320436537d2d4cbf549f26b35f275c20b9c645116b1'
OFFICIAL, NAME, SEQUENCE = '20261214-usb53-v1-21-beta', '20261227-usb53-v1-21-carplay-hybridmode', 2026122704
OVERLAY = REPO / 'Tools/hmi-local/overlay/performance'
SOURCES = OVERLAY / 'src/moi3/performance'
I18N = 'moi3/tile-runtime/i18n/'
WORKER = REPO / 'Tools/moi3-carplay-cluster'
JAVA = ('CarplaySettings', 'MapSourceSettings', 'ClusterMapSettings', 'ClusterPixelControl',
        'ClusterSettingsNavigation', 'HmiPlusSettings', 'TileSettingsPanel',
        'HybridState', 'HybridTap', 'HybridGoal', 'HybridControl', 'HybridMemory', 'HybridVehicle', 'HybridTile', 'HybridPage',
        'NativePerformance', 'NativeTileSpec', 'PerformanceExtension', 'PerformancePage', 'NativePerformanceGate', 'TilePageVisibility', 'TileIcons')
NEW_TEXT = re.compile(rb'(maps\.|tile\.(group\.Hybrid|page\.hybrid\w+|hybrid\.\w+)=)')
NEW_TEXTS = 28 + 12
TILE_FILES = {'META-INF/APP-UI.SEAT-FactoryHybridTile.MF': 'resources/META-INF/APP-UI.SEAT-FactoryHybridTile.MF',
              'moi3/performance/icons/hybrid.png': 'assets/hybrid.png'}
CLUSTER_NEW = ('carplay-supervisor', 'carplay-sender', 'carplay-receiver.so', 'activate.py', 'boot-register-map.sh')
EXPECTED_CHANGES = {'CHANGELOG.md', 'START_HERE.html', 'HMI+/package.json', 'HMI+/installer/engine.py',
                    'HMI+/system/cluster/SHA256SUMS', 'HMI+/system/cluster/boot-register.sh',
                    'HMI+/system/hmi/manifest.json', 'HMI+/system/hmi/modules.properties',
                    'HMI+/system/hmi/modules/tile-runtime.jar'}
NOTICES = 'THIRD_PARTY_NOTICES.txt'
EXPECTED_NEW = {'HMI+/system/cluster/' + name for name in CLUSTER_NEW} | {NOTICES}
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


def java(javac, hmi, supplier, stock, work):
    """Compile the changed classes against the shipped modules and the JARs of the head unit."""
    jars = sorted(supplier.rglob('*.jar'))
    main = [jar for jar in jars if sha(jar.read_bytes()) == stock]
    if not main:
        fail(f'{supplier}: no JAR with SHA-256 {stock}, the main HMI JAR of software 1988 and 1989')
    classes = work / 'classes'
    classes.mkdir()
    path = os.pathsep.join(map(str, [*main, *jars, hmi / 'loader.jar', *sorted((hmi / 'modules').glob('*.jar'))]))
    run(javac, '--release', '8', '-Xlint:-options', '-encoding', 'UTF-8', '-proc:none', '-implicit:none', '-cp', path, '-d', classes,
        *(SOURCES / (name + '.java') for name in JAVA))
    fresh = {p.relative_to(classes).as_posix(): p.read_bytes() for p in classes.rglob('*.class')}
    check_references(hmi, fresh, jars)
    return fresh


def read_classes(jars):
    result = {}
    for jar in jars:
        with zipfile.ZipFile(jar) as archive:
            for name in archive.namelist():
                if name.endswith('.class') and name[:-6] not in result:
                    result[name[:-6]] = archive.read(name)
    return result


def check_references(hmi, fresh, jars):
    """Every class, field and method in use must exist in the shipped modules or in the head unit's JARs."""
    supplier = read_classes(jars)
    shipped = {name: info(data) for name, data in read_classes([hmi / 'loader.jar', *(hmi / 'modules').glob('*.jar')]).items()}
    new = {name[:-6]: info(data) for name, data in fresh.items()}
    stale = [n for n in shipped if n not in new and any(n.startswith(f'moi3/performance/{j}$') for j in JAVA)]
    if stale:
        fail(f'shipped inner classes would go stale: {stale}')
    known = {**shipped, **new}

    def entry(name):
        if name not in known:
            known[name] = info(supplier[name]) if name in supplier else None
        return known[name]

    def resolves(ref):
        todo, seen = [ref[0]], set()
        while todo:
            at = todo.pop(0)
            if not at or at in seen:
                continue
            seen.add(at)
            if at.startswith('java/'):
                # javac compiled against the Java 8 API. A supplier class may inherit from there.
                return True
            found = entry(at)
            if not found:
                return False
            if any((name, descriptor) == ref[2:4] and (kind == 'F') == (ref[1] == 'F') and bool(access & 8) == ref[4]
                   for kind, access, name, descriptor in found['members']):
                return True
            todo += [*found['interfaces'], found['super']] if ref[1] == 'I' else [found['super'], *found['interfaces']]
        return False
    count = 0
    for name, user in {**shipped, **new}.items():
        for ref in user['refs']:
            if ref[0].startswith(('java/', '[')) or name not in new and ref[0] not in new:
                continue
            count += 1
            if not (entry(ref[0]) if ref[1] == 'T' else resolves(ref)):
                fail(f'{name} uses {ref}, which does not exist')
    print(f'  {len(new)} classes, {count} references resolved')


def tile_runtime(old, fresh):
    with zipfile.ZipFile(io.BytesIO(old)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    for name in [n for n in members if n.startswith(I18N)]:
        text = (OVERLAY / 'resources' / name).read_bytes().replace(b'\r\n', b'\n')
        shipped = members[name].replace(b'\r\n', b'\n').split(b'\n')
        added = [line for line in text.split(b'\n') if line not in shipped]
        if [line for line in text.split(b'\n') if line in shipped] != shipped or len(added) != NEW_TEXTS or not all(map(NEW_TEXT.match, added)):
            fail(f'{name}: only the {NEW_TEXTS} new map and hybrid strings may differ')
        members[name] = text
    for name, source in TILE_FILES.items():
        if name in members:
            fail(f'{name} is already in the release')
        data = (OVERLAY / source).read_bytes()
        members[name] = data if name.endswith('.png') else data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
    members.update(fresh)
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        for name in sorted(members):
            module_tools.add(archive, name, members[name])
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


def assemble(files, binaries, runtime_jar, notes):
    """Return the complete new file map."""
    files = dict(files)
    cluster, hmi = 'HMI+/system/cluster/', 'HMI+/system/hmi/'
    files[cluster + 'boot-register-map.sh'] = files[cluster + 'boot-register.sh']
    for name in ('boot-register.sh', 'activate.py'):
        files[cluster + name] = (WORKER / name).read_bytes().replace(b'\r\n', b'\n')
    for name, data in binaries.items():
        files[cluster + name] = data
    listing = {name[len(cluster):]: sha(data) for name, data in files.items() if name.startswith(cluster) and not name.endswith('/SHA256SUMS')}
    files[cluster + 'SHA256SUMS'] = ''.join(f'{value}  {name}\n' for name, value in sorted(listing.items())).encode()
    old, new = sha(files[hmi + 'modules/tile-runtime.jar']), sha(runtime_jar)
    files[hmi + 'modules/tile-runtime.jar'] = runtime_jar
    files[hmi + 'modules.properties'] = once(files[hmi + 'modules.properties'].decode(), old, new, 'modules.properties').encode()
    manifest = json.loads(files[hmi + 'manifest.json'])
    [module] = [m for m in manifest['modules'] if m['id'] == 'tile-runtime']
    module['sha256'] = new
    manifest['config_sha256'] = sha(files[hmi + 'modules.properties'])
    files[hmi + 'manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    files['HMI+/installer/engine.py'] = patch_engine(files['HMI+/installer/engine.py'].decode()).encode()
    package = json.loads(files['HMI+/package.json'])
    if package['release'] != OFFICIAL or package['sequence'] >= SEQUENCE:
        fail('unexpected base release')
    package.update(release=NAME, base=OFFICIAL, sequence=SEQUENCE)
    for name in EXPECTED_NEW - {NOTICES}:
        package['files'][name[5:]] = ''
    package['files'] = {name: sha(files['HMI+/' + name]) for name in sorted(package['files'])}
    files['HMI+/package.json'] = (json.dumps(package, indent=2) + '\n').encode()
    files['CHANGELOG.md'] = like(files['CHANGELOG.md'], notes[0]) + files['CHANGELOG.md']
    files[NOTICES] = (HERE / NOTICES).read_bytes().replace(b'\r\n', b'\n')
    heading, start = b'<h1>HMI+ 1.21 Beta</h1>', files['START_HERE.html']
    if start.count(heading) != 1:
        fail('START_HERE heading')
    files['START_HERE.html'] = start.replace(heading, like(start, '<h1>HMI+ 1.21 Beta + CarPlay cluster and hybrid tile (unofficial fork build)</h1>\n' + notes[1].rstrip('\n')))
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
    parser.add_argument('--supplier', type=Path, required=True, help='folder with the JARs of your own head unit, only read')
    parser.add_argument('--sources', type=Path, required=True, help='folder with ' + ' and '.join(THIRD_PARTY))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    raw = args.release_zip.read_bytes()
    if sha(raw) != RELEASE_SHA256:
        fail('this is not the official USB53 ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        items = archive.infolist()
        original = {i.filename: archive.read(i) for i in items}
    with tempfile.TemporaryDirectory(prefix='carplay-package-') as folder:
        work = Path(folder)
        hmi = work / 'hmi'
        (hmi / 'modules').mkdir(parents=True)
        for name, data in original.items():
            if name.startswith('HMI+/system/hmi/') and name.endswith('.jar'):
                (hmi / name[len('HMI+/system/hmi/'):]).write_bytes(data)
        print('Native worker')
        binaries = native(args.zig, args.sources, work)
        print('Settings and tile classes')
        stock = json.loads(original['HMI+/system/hmi/manifest.json'])['main_jar_sha256']
        fresh = java(args.javac, hmi, args.supplier, stock, work)
    jar = tile_runtime(original['HMI+/system/hmi/modules/tile-runtime.jar'], fresh)
    notes = [(HERE / name).read_text(encoding='utf-8') for name in ('CHANGELOG-entry.md', 'START_HERE-entry.html')]
    files = assemble(original, binaries, jar, notes)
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
