#!/usr/bin/env python3
"""Installs the packaged worker in the container like the installer does and walks through a drive.

usage: drive.py <loopback host> [silent|factory]     expects /package.zip, and the clips and qemu_gap.so in /clips"""
import glob
import hashlib
import json
import os
import pwd
import shutil
import signal
import subprocess
import sys
import time
import zipfile

HOST, MODE = sys.argv[1], sys.argv[2:]
RELEASE = '/vw/hmiplus/releases/test-release'
CLUSTER, SETTINGS, RUN = RELEASE + '/cluster', '/vw/moi3-hmi-trial', '/run/hmiplus-carplay'
LOG, checks = '/sim/log', []
WORKER_LOG = RUN + '.log'


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what), flush=True)
    checks.append(bool(ok))
    if not ok:
        for name in sorted(glob.glob(LOG + '/*')) + glob.glob(WORKER_LOG + '*'):
            print('--- ' + name, open(name, errors='replace').read()[-3500:], sep='\n')
        sys.exit(1)


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w') as f:
        f.write(text)
    os.chmod(path + '.new', mode)
    os.rename(path + '.new', path)


def text(path):
    with open(path) as f:
        return f.read()


def kombi():
    return json.load(open('/sim/kombi.json'))


def alive(source, age=.5):
    return time.time() - kombi()['last'].get(source, 0) < age


def until(test, seconds):
    start = time.time()
    while time.time() - start < seconds:
        if test():
            return time.time() - start
        time.sleep(.05)
    return None


def select(cluster, tile='native_navigation'):
    write(SETTINGS + '/map-selection.ini', 'cluster=%s\nnavigation_tile=%s\n' % (cluster, tile))


def start(name, command, **options):
    return subprocess.Popen(command, stdout=open(LOG + '/' + name, 'a'), stderr=subprocess.STDOUT, **options)


def supervisor():
    os.makedirs(RUN, exist_ok=True)
    return start('supervisor', [CLUSTER + '/carplay-supervisor'], cwd=CLUSTER)


def script(*command):
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).communicate()[0]


# --- stage the package
for folder in ('/sim', LOG, CLUSTER, SETTINGS, '/run/hmiplus', '/smack'):
    os.makedirs(folder, exist_ok=True)
with zipfile.ZipFile('/package.zip') as z:
    for name in z.namelist():
        if name.startswith('HMI+/system/cluster/') and not name.endswith('/'):
            with open(CLUSTER + '/' + os.path.basename(name), 'wb') as f:
                f.write(z.read(name))
            os.chmod(f.name, 0o644)        # what an installer without this release's engine does
subprocess.check_call(['ip', 'link', 'add', 'eth0.3', 'type', 'dummy'])
subprocess.check_call(['ip', 'link', 'set', 'eth0.3', 'up'])
subprocess.check_call(['ip', 'link', 'set', 'lo', 'up'])
write('/smack/load2', '')
write('/usr/local/bin/chsmack', '#!/bin/sh\necho "$@" >>/sim/log/chsmack\n', 0o755)
write('/usr/local/bin/systemctl', '#!/bin/sh\necho "$@" >>/sim/log/systemctl\n', 0o755)
listed = [line.split('  ') for line in text(CLUSTER + '/SHA256SUMS').splitlines()]
check(all(hashlib.sha256(open(CLUSTER + '/' + n, 'rb').read()).hexdigest() == h for h, n in listed)
      and {n for _, n in listed} == set(os.listdir(CLUSTER)) - {'SHA256SUMS'}, 'packaged cluster files match SHA256SUMS')

# --- boot script: unknown firmware, then a known one
write('/run/hmiplus/release', RELEASE)
write('/run/hmiplus/boot-health.gate', 'allow %s\n' % RELEASE)
UNIT = '/run/systemd/system/hmiplus-carplay-cluster.service'
write('/lge/app_rw/smartlink/carplay/carplay.sh', 'x')
for name in ('smartlink/carplay/carplay', 'lib64/libAirPlay.so', 'lib64/libCarPlayAppFramework.so'):
    write('/lge/app_rw/' + name, 'x')
output = script('/bin/sh', CLUSTER + '/boot-register.sh')
check('CARPLAY_SKIPPED unknown firmware' in output and not os.path.exists(UNIT), 'worker stays off on unknown CarPlay files')
original = text(CLUSTER + '/activate.py')
hashes = {'1989': ('carplay.sh', 'ee8113e6', '838030ca', '01da7128')}
check(all(h in original for h in hashes['1989'][1:]), 'MU1989 receiver profile is in the package')
# The factory receiver is not available. Replace the firmware check and the injection, nothing else.
write(CLUSTER + '/activate.py', 'import sys\nprint("CarPlay firmware MU1989" if sys.argv[1:] else open("/sim/phone.pid").read())\n')
write('/run/hmiplus/boot-health.gate', 'oem %s\n' % RELEASE)
script('/bin/sh', CLUSTER + '/boot-register.sh')
check(not os.path.exists(UNIT), 'worker stays off when the factory HMI was started')
write('/run/hmiplus/boot-health.gate', 'allow %s\n' % RELEASE)
output = script('/bin/sh', CLUSTER + '/boot-register.sh')
unit = text(UNIT) if os.path.exists(UNIT) else output
check('ExecStart=%s/carplay-supervisor\n' % CLUSTER in unit and 'WorkingDirectory=%s\n' % CLUSTER in unit, 'boot script registers the service')
check('start --no-block hmiplus-carplay-cluster.service' in text(LOG + '/systemctl') and 'carplay.service' not in text(LOG + '/systemctl'), 'no phone service is restarted')
check(all(os.access(CLUSTER + '/' + n, os.X_OK) for n in ('carplay-supervisor', 'carplay-sender'))
      and '-a common::bin %s/carplay-sender' % CLUSTER in text(LOG + '/chsmack'), 'boot script repairs mode and label after an old installer')
os.unlink(UNIT)
write('/usr/local/bin/chmod', '#!/bin/sh\ncase "$*" in */vw/*) exit 1;; esac\nexec /bin/chmod "$@"\n', 0o755)
script('/bin/sh', CLUSTER + '/boot-register.sh')
check(os.path.exists(UNIT), 'correct files also start from a read-only /vw')
os.unlink('/usr/local/bin/chmod')

# --- receiver library
loader = 'import sys,ctypes;sys.argv=["x"];h=ctypes.CDLL(%r,mode=2);print(all(hasattr(h,n) for n in ("AirPlayInfoArrayAddScreenDisplay","AirPlayReceiverSessionSetup","AirPlayCopyServerInfo")))'
check(script('python', '-c', loader % (CLUSTER + '/carplay-receiver.so')).strip() == 'True', 'receiver loads with RTLD_NOW on glibc 2.23')
symbols = original.split("if __name__ == '__main__':")[0] + '\nprint(sorted(k for k in elf_dynsym(%r) if k.startswith("AirPlay")))' % (CLUSTER + '/carplay-receiver.so')
write('/sim/symbols.py', symbols)
check(script('python', '-B', '/sim/symbols.py').count('AirPlay') == 3, 'activate.py finds the three receiver entry points')

# The installer creates the release folder with mode 0700, and carplay.service has its own user.
os.chmod(RELEASE, 0o700)
load = ['su', '-s', '/bin/sh', 'sint_sec_carplay_display', '-c']
check('Permission denied' in script(*load + ['python -c "import ctypes;ctypes.CDLL(\'%s/carplay-receiver.so\')"' % CLUSTER]), 'CarPlay user cannot open the release folder')
write(CLUSTER + '/publish.py', original.split("if __name__ == '__main__':")[0] + '\nprint(publish_receiver())\n')
copies = [script('python', '-B', CLUSTER + '/publish.py').strip() for _ in range(2)]
inode = os.stat(copies[0]).st_ino
copies.append(script('python', '-B', CLUSTER + '/publish.py').strip())
os.unlink(CLUSTER + '/publish.py')
check(len(set(copies)) == 1 and os.stat(copies[0]).st_ino == inode and not copies[0].startswith(RUN + '/'), 'receiver copy keeps its inode until reboot')
check('ok' in script(*load + ['python -c "import ctypes;ctypes.CDLL(\'%s\',mode=2);print(\'ok\')"' % copies[0]]), 'CarPlay user can load the receiver copy')
check(all('-a common::lib ' + p in text(LOG + '/chsmack') for p in (os.path.dirname(copies[0]), copies[0])), 'receiver copy gets a label that the CarPlay service may read')

# --- start the car
if os.path.exists('/clips/qemu_gap.so'):
    os.environ['LD_PRELOAD'] = '/clips/qemu_gap.so'
shutil.copy(CLUSTER + '/carplay-sender', '/sim/multi-screen-server')
os.chmod('/sim/multi-screen-server', 0o755)
for name in ('native', 'phone'):
    shutil.copy('/clips/%s.h264' % name, '/sim')
if 'factory' in MODE:      # the head unit's own display service, from its file system in /firmware
    for name in ('proc', 'dev'):
        subprocess.check_call(['mount', '--bind', '/' + name, '/firmware/' + name])
    start('display-service', ['env', '-u', 'LD_PRELOAD', 'LD_LIBRARY_PATH=/lge/app_ro/lib64:/lge/app_rw/lib64', 'chroot', '/firmware', '/lge/app_ro/graphics/multi-display/rsi-display-management'])
car = start('mss', ['python3', '/t/multi-screen-server.py', HOST] + MODE)
start('kombi', ['python3', '/t/kombi.py'])
user = pwd.getpwnam('sint_sec_carplay_display')
phone = start('phone', ['python3', '/t/phone.py'], preexec_fn=lambda: (os.setgid(user.pw_gid), os.setuid(user.pw_uid)))
write('/sim/phone.pid', str(phone.pid))
check(until(lambda: os.path.exists('/sim/kombi.json') and alive('native'), 20), 'native map reaches the cluster')
native_port = kombi()['ports']['native']

select('android_auto')
write(SETTINGS + '/map-sources.ini', 'cluster=native_navigation\nnavigation_tile=native_navigation\n')
worker = supervisor()
check(until(lambda: os.path.exists(RUN + '/ready') and os.path.exists('/run/hmiplus/carplay-ready'), 10), 'worker announces CarPlay to the HMI')
check(until(lambda: '-a hmi::app /run/hmiplus/carplay-ready' in text(LOG + '/chsmack'), 5), 'HMI marker gets the HMI label')
check(until(lambda: text(SETTINGS + '/map-sources.ini').startswith('cluster=android_auto\n'), 5), 'Android Auto choice is passed to the 1.21 guard')

select('carplay')
check(until(lambda: text(SETTINGS + '/map-sources.ini').startswith('cluster=native_navigation\n'), 5), 'Android Auto releases the cluster for CarPlay')
time.sleep(3)
check(alive('native') and 'carplay' not in kombi()['seen'], 'native map stays while no iPhone sends video')

open('/sim/phone.on', 'w').close()
took = until(lambda: alive('carplay') and not alive('native'), 20)
check(took, 'CarPlay map takes over (%.1f s after the first video)' % (took or 0))
check(kombi()['ports']['carplay'] == native_port, 'CarPlay uses the UDP source port of the native stream')
time.sleep(4)
native = kombi()['seen']['native']
time.sleep(2)
check(alive('carplay') and kombi()['seen']['native'] == native, 'only CarPlay transmits while it is active')
steps = lambda: sum(line.count('+1') for line in text(LOG + '/phone').splitlines() if ' control ' in line)
check(until(lambda: steps() >= 5, 10), 'every steering wheel step reaches the phone, also after its control connection was lost')
check(text(WORKER_LOG).count('[wheel] rsi=') == 1, 'the steering wheel process keeps running')

write(SETTINGS + '/carplay.ini', 'center=0\npreset=0\ninsets=56,80,368,368\nscene=map,top,u,u,u\n')
check(until(lambda: "b'v0\\n'" in text(LOG + '/phone'), 5), 'a preset change is sent live')
check(alive('carplay'), 'video continues after the change')

os.unlink('/sim/phone.on')
took = until(lambda: alive('native') and not alive('carplay', 2), 25)
check(took, 'native map returns after a disconnect (%.1f s)' % (took or 0))
check(until(lambda: not os.path.exists(RUN + '.parked'), 12), 'recovery journal is cleared')
open('/sim/phone.on', 'w').close()
check(until(lambda: alive('carplay') and not alive('native'), 25), 'CarPlay takes over again after a reconnect')

select('native_navigation', 'android_auto')
check(until(lambda: alive('native') and not alive('carplay', 2), 25), 'choosing the native map gives the cluster back')
check(until(lambda: text(SETTINGS + '/map-sources.ini') == 'cluster=native_navigation\nnavigation_tile=android_auto\n', 15), 'tile source is passed on')

select('carplay')
check(until(lambda: alive('carplay') and not alive('native'), 25), 'CarPlay active before the crash test')
worker.send_signal(signal.SIGKILL)
worker.wait()
code = subprocess.call([CLUSTER + '/carplay-supervisor', '--restore'], cwd=CLUSTER, stdout=open(LOG + '/restore', 'w'), stderr=subprocess.STDOUT)
check(code == 0 and until(lambda: alive('native') and not alive('carplay', 2), 15), 'a killed worker is cleaned up by the service stop command')
check(not os.path.exists(RUN + '/ready') and not os.path.exists('/run/hmiplus/carplay-ready'), 'HMI markers are withdrawn')

worker = supervisor()
check(until(lambda: alive('carplay') and not alive('native'), 25), 'restarted worker takes over again')
check(all(line in text(WORKER_LOG) for line in ('taking over port %d' % native_port[0], 'CarPlay map runs in the cluster', 'no more video from the phone')), 'worker log tells what happened')
with open(WORKER_LOG, 'a') as f:
    f.write('x' * 300000)
check(until(lambda: os.path.getsize(WORKER_LOG) < 100000 and 'supervisor start' in text(WORKER_LOG + '.first'), 5), 'worker log stays small and keeps the beginning')
worker.terminate()
check(worker.wait(timeout=30) == 0 and until(lambda: alive('native') and not alive('carplay', 2), 15), 'a clean stop restores the native map')
check(kombi()['lost'] == 0 and kombi()['sessions'] == 4, 'four takeovers without a gap in the RTP sequence')
for name in glob.glob('/sim/cluster*.ts'):
    shutil.copy(name, '/out')
shutil.rmtree('/out/log', ignore_errors=True)
shutil.copytree(LOG, '/out/log')
for name in glob.glob(WORKER_LOG + '*'):
    shutil.copy(name, '/out/log')
print('SIMULATION_OK %d checks on %s %s' % (len(checks), HOST, ' '.join(MODE)), flush=True)
os.kill(car.pid, signal.SIGTERM)
os._exit(0)
