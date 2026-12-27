#!/usr/bin/env python
"""Stages the finished package with its own installer engine into a scratch root (Python 2.7 and 3).

usage: engine_check.py <package.zip> <scratch dir>     The JVM validation of the factory HMI is faked."""
from __future__ import print_function
import io, json, os, py_compile, shutil, stat, subprocess, sys, zipfile
sys.dont_write_bytecode = True

archive, work = sys.argv[1], sys.argv[2]
usb, root = os.path.join(work, 'usb/HMI+'), os.path.join(work, 'root')
with zipfile.ZipFile(archive) as z:
    assert not any(n.startswith('/') or '..' in n for n in z.namelist())
    z.extractall(os.path.join(work, 'usb'))
for name in ('installer/engine.py', 'installer/compatibility.py', 'system/cluster/activate.py'):
    py_compile.compile(os.path.join(usb, name), os.path.join(work, 'x.pyc'), doraise=True)
for name in ('boot-register.sh', 'boot-register-map.sh'):
    subprocess.check_call(['sh', '-n', os.path.join(usb, 'system/cluster', name)])

engine = {'__file__': os.path.join(usb, 'installer/engine.py'), '__name__': 'engine'}
with open(engine['__file__'], 'rb') as f:
    exec(compile(f.read(), engine['__file__'], 'exec'), engine)
labels, answers = {}, [u'Gr\xfc\xdfe {"data":[]}\n']


def runner(args, timeout=60):
    if args[0] == 'chsmack':
        labels[args[-1]] = args[1:-1]
    elif args[0] in ('curl', 'cat', 'systemctl') or args[:2] == ['sh', '-c'] and 'dmesg' in args[2]:
        if not answers:
            raise engine['Stop']('no answer')
        return answers[0]
    elif args[0].endswith('hmi/validate.sh'):
        return '[HMI+ VALIDATED]'
    return ''


os.makedirs(os.path.join(root, 'etc/gem/esd'))
os.makedirs(os.path.join(root, 'vw/moi3-hmi-trial'))
device = engine['Device'](root, runner)
device.audio_plan = lambda: (b'', b'', False, False, '')
package = device.package(usb)
main = sorted(package['stock'])[0]
device.support = dict(status='supported', version='H42.325.153', main_sha256=main, main='x', native_enabled=True, native_variant='1989')
release = device.stage(package)
cluster = os.path.join(release, 'cluster')
mode = lambda name: stat.S_IMODE(os.stat(os.path.join(cluster, name)).st_mode)
label = lambda name: next(v for k, v in labels.items() if k.endswith('/cluster/' + name))
for name in ('carplay-supervisor', 'carplay-sender', 'cluster-live-guarded'):
    assert mode(name) == 0o755 and label(name) == ['-a', 'common::bin'], (name, oct(mode(name)), label(name))
for name in ('carplay-receiver.so', 'activate.py', 'boot-register.sh', 'boot-register-map.sh'):
    assert label(name) == ['-a', 'common::lib'], (name, label(name))
listed = dict(reversed(line.split('  ')) for line in io.open(os.path.join(cluster, 'SHA256SUMS')).read().splitlines())
assert {'carplay-supervisor', 'carplay-sender', 'carplay-receiver.so', 'activate.py', 'boot-register-map.sh'} <= set(listed)
assert os.path.basename(release).startswith(package['release'] + '-') and len(os.path.basename(release)) <= 80

with io.open(os.path.join(device.home, 'current'), 'w') as f:
    f.write(u'' + os.path.basename(release))
with io.open(os.path.join(root, 'vw/moi3-hmi-trial/carplay.ini'), 'w') as f:
    f.write(u'center=0\n')
os.makedirs(os.path.join(root, 'run/hmiplus-carplay-receiver'))
for name in ('hmiplus-carplay.log', 'hmiplus-carplay.log.first', 'hmiplus-carplay-receiver/receiver.log'):
    with io.open(os.path.join(root, 'run', name), 'w') as f:
        f.write(u'' + name)
device.diagnostics()
folder = next(os.path.join(usb, 'logs', n) for n in os.listdir(os.path.join(usb, 'logs')) if n[0] == '2')
saved = os.listdir(folder)
assert {'carplay.ini', 'hmiplus-carplay.log', 'hmiplus-carplay.log.first', 'receiver.log', 'carplay-services.txt', 'carplay-smack.txt', 'udp6.txt',
        'display-displays.json', 'display-streams.json', 'display-surfaces.json', 'installed.json'} <= set(saved), saved
assert io.open(os.path.join(folder, 'display-surfaces.json'), encoding='utf-8').read() == answers[0]
del answers[:]
shutil.rmtree(os.path.join(usb, 'logs'))
device.diagnostics()        # no command answers: the export still succeeds and says why
folder = next(os.path.join(usb, 'logs', n) for n in os.listdir(os.path.join(usb, 'logs')) if n[0] == '2')
for name in ('carplay-services.txt', 'display-surfaces.json', 'udp6.txt'):
    assert io.open(os.path.join(folder, name), encoding='utf-8').read().startswith('Not available: '), name
print('ENGINE_OK python %d.%d %s' % (sys.version_info[0], sys.version_info[1], os.path.basename(release)))
