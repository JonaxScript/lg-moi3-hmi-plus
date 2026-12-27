#!/usr/bin/env python3
"""Test a finished package: settings classes, hybrid tile logic, settings parser, installer staging and a simulated drive.

Needs a JDK (8 or newer), Zig and Docker with ARM64 emulation. Takes about two minutes."""
import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = 'hmiplus-carplay-sim:arm64'
CLIPS = '''apk add -q ffmpeg && for n in phone:testsrc2 native:smptebars; do
ffmpeg -v error -y -f lavfi -i ${n#*:}=s=1280x480:r=30 -t 6 -c:v libx264 -profile:v main -pix_fmt yuv420p -bf 0 -g 60 -b:v 2M \\
 -x264-params aud=1:repeat-headers=1:scenecut=0 -f h264 /clips/${n%%:*}.h264 || exit 1; done'''
# Every takeover must decode without an error. The last access unit is cut off by the takeover and does not count.
DECODE = '''apk add -q ffmpeg; for f in /out/*/cluster*.ts; do
n=$(ffprobe -v quiet -count_frames -show_entries stream=nb_read_frames -of csv=p=0 $f | head -1 | tr -dc 0-9)
ffmpeg -v quiet -y -i $f -c copy -frames:v $((n-1)) /tmp/x.ts
[ "$n" -gt 2 ] && [ -z "$(ffmpeg -v error -i /tmp/x.ts -f null - 2>&1 | grep -v 'non monoton')" ] || { echo "BAD $f"; exit 1; }
done; echo "DECODE_OK $(ls /out/*/cluster*.ts | wc -l) takeovers"'''


def run(*command, **options):
    result = subprocess.run([str(part) for part in command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', **options)
    if result.returncode:
        raise SystemExit(result.stdout + '\nFAILED: ' + ' '.join(map(str, command[:12])))
    return result.stdout


def docker(*arguments, mounts=(), platform='linux/arm64', net='none', options=()):
    volumes = [part for source, target in mounts for part in ('-v', f'{source}:{target}')]
    return run('docker', 'run', '--rm', '--platform', platform, '--cap-add', 'NET_ADMIN', '--network', net, *options, *volumes, *arguments)


def last(text):
    return [line for line in text.splitlines() if '_OK' in line][-1]


def settings(a, work):
    """The packaged classes write every scene; the worker's parser must read the same values."""
    hmi, stubs, out = work / 'hmi', work / 'stubs', work / 'java'
    for folder in (hmi, stubs, out / 'state', out / 'reconnect', out / 'hybrid', out / 'stub-classes', out / 'tests', out / 'fakes'):
        folder.mkdir(parents=True)
    with zipfile.ZipFile(a.package) as z:
        for name in z.namelist():
            if name.endswith('.jar') and name.startswith('HMI+/system/hmi/'):
                (hmi / Path(name).name).write_bytes(z.read(name))
    java, javac = (Path(a.jdk) / 'bin' / tool for tool in ('java', 'javac'))
    options = ['--release', '8', '-Xlint:-options', '-encoding', 'UTF-8', '-proc:none', '-implicit:none']
    run(sys.executable, '-I', HERE.parent / 'stubs.py', stubs)
    run(javac, *options, '-d', out / 'stub-classes', *stubs.rglob('*.java'))
    run(javac, *options, '-d', out / 'fakes', *HERE.glob('fakes/*.java'))
    path = [out / 'tests', out / 'stub-classes', *sorted(hmi.glob('*.jar'))]
    joined = os.pathsep.join(map(str, path))
    run(javac, *options, '-cp', os.pathsep.join([joined, str(out / 'fakes')]), '-d', out / 'tests', *HERE.glob('*.java'))
    results = [last(run(java, '-Duser.language=de', '-cp', joined, 'moi3.performance.CarplaySettingsCheck', out / 'state')),
               last(run(java, '-cp', os.pathsep.join([joined, str(out / 'fakes')]), 'moi3.performance.ReconnectCheck', out / 'reconnect')),
               last(run(java, '-cp', joined, 'moi3.performance.HybridCheck', out / 'hybrid'))]
    run(a.zig, 'cc', '-target', 'aarch64-linux-gnu.2.23', '-std=gnu11', '-O2', '-o', out / 'parser', HERE / 'settings_check.c')
    return results + [last(docker(IMAGE, 'sh', '-c', 'cp /j/parser /tmp && chmod 755 /tmp/parser && cd /tmp && ./parser /j/state/cases.bin', mounts=[(out, '/j:ro')]))]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('package')
    p.add_argument('--jdk', required=True, help='JDK folder')
    p.add_argument('--zig', required=True)
    p.add_argument('--firmware', help='folder or Docker volume with the file system of your own head unit, only read: also drive with its real display service')
    p.add_argument('--keep', help='keep the work folder here')
    a = p.parse_args()
    a.package = Path(a.package).resolve()
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(a.keep).resolve() if a.keep else Path(temporary)
        clips = work / 'clips'
        clips.mkdir(parents=True)
        if subprocess.run(['docker', 'image', 'inspect', IMAGE], capture_output=True).returncode:
            run('docker', 'build', '--platform', 'linux/arm64', '-t', IMAGE, HERE / 'sim')
        native = 'linux/' + run('docker', 'version', '--format', '{{.Server.Arch}}').strip()
        docker('alpine:3.22', 'sh', '-c', CLIPS, mounts=[(clips, '/clips')], platform=native, net='bridge')
        run(a.zig, 'cc', '-target', 'aarch64-linux-gnu.2.17', '-O2', '-shared', '-fPIC', '-o', clips / 'qemu_gap.so', HERE / 'sim/qemu_gap.c', '-ldl')

        def drive(name, *arguments, mounts=(), options=()):
            (work / 'out' / name).mkdir(parents=True)
            return [last(docker(IMAGE, 'python3', '/t/drive.py', *arguments,
                                mounts=[(a.package, '/package.zip:ro'), (clips, '/clips:ro'), (HERE / 'sim', '/t:ro'), (work / 'out' / name, '/out'), *mounts], options=options))]

        def engine(python):
            return [last(docker(IMAGE, python, '/t/engine_check.py', '/package.zip', '/tmp/w', mounts=[(a.package, '/package.zip:ro'), (HERE, '/t:ro')]))]
        with ThreadPoolExecutor(6) as pool:
            jobs = [pool.submit(settings, a, work), pool.submit(engine, 'python'), pool.submit(engine, 'python3'),
                    pool.submit(drive, 'ipv4', '127.0.0.1'), pool.submit(drive, 'ipv6', '::1'), pool.submit(drive, 'silent', '127.0.0.1', 'silent')]
            if a.firmware:
                jobs.append(pool.submit(drive, 'factory', '::1', 'factory', mounts=[(a.firmware, '/firmware:ro')],
                                        options=['--cap-add', 'SYS_ADMIN', '--tmpfs', '/firmware/run', '--tmpfs', '/firmware/tmp']))
            for job in jobs:
                print('\n'.join(job.result()), flush=True)
        print(last(docker('alpine:3.22', 'sh', '-c', DECODE, mounts=[(work / 'out', '/out:ro')], platform=native, net='bridge')))
    print('ALL_OK')


if __name__ == '__main__':
    main()
