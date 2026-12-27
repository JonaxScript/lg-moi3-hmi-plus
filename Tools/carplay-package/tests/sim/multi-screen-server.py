#!/usr/bin/env python3
"""Stand-in for the factory RSI display management, multi-screen-server and map renderer services.

The idea of a local RSI mock comes from lipedesign/mib3-moi3-altscreen (camada3/rsi_mock.py, MIT).
The JSON shapes follow the checks HMI+ 1.21 already makes on MU1988/MU1989: {"status":"ok","data":...},
UUID ids and internalIdentifier "33". The file name matters: the worker finds the process by it.
Nothing listens on port 54321, like in a car whose trace output is switched off."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

HOST, NATIVE_PORT = sys.argv[1], 42993      # the source port in MS-S of MU1989
SILENT = 'silent' in sys.argv      # the encoder does not start again until a resync edge
BASE = '/displaymanagement/'
IDS = {'displays': '11111111-aaaa-4bbb-8ccc-000000000001', 'streamParameters': '11111111-aaaa-4bbb-8ccc-000000000002',
       'renderingSurfaces': '11111111-aaaa-4bbb-8ccc-000000000003'}
uri = lambda c, i=None: BASE + c + '/' + (i or IDS[c])
ref = lambda c, name: {'id': IDS[c], 'name': name, 'uri': uri(c)}
DATA = {
    'displays': [dict(ref('displays', 'navi-kombi-display'), width=1280, height=480)],
    'streamParameters': [dict(ref('streamParameters', 'navi-kombi-streamparameters'), ip='ff14::2:4', port=42800, framerate=30, resync=False)],
    'renderingSurfaces': [
        dict(ref('renderingSurfaces', 'navi-kombi-renderingsurface'), internalIdentifier='33', width=1280, height=480,
             display=ref('displays', 'navi-kombi-display'), streamParameters=ref('streamParameters', 'navi-kombi-streamparameters')),
        {'id': 'other', 'name': 'home-tile', 'uri': uri('renderingSurfaces', 'other'), 'internalIdentifier': '330', 'width': 10, 'height': 10,
         'display': {'id': 'x', 'name': 'main', 'uri': uri('displays', 'x')}}],
}
lock, encoder = threading.RLock(), [None]


def say(*words):
    print('%.2f [mss]' % time.time(), *words, flush=True)


def surface():
    return next((s for s in DATA['renderingSurfaces'] if s['name'] == 'navi-kombi-renderingsurface'), None)


def follow(start=not SILENT):
    """Run or stop the native encoder like MS-S does when the surface link changes."""
    linked = bool(surface() and surface().get('streamParameters'))
    if linked and not encoder[0] and start:
        encoder[0] = subprocess.Popen(['/sim/multi-screen-server', '--in', '/sim/native.h264', '--loop', '--realtime', '--ssrc', '111',
                                       '--sport', str(NATIVE_PORT), '--dst', 'ff14::2:4%eth0.3', '--port', '42800', '--conn-state', 'off'],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        say('native encoder started')
    elif not linked and encoder[0]:
        encoder[0].kill()
        encoder[0].wait()
        encoder[0] = None
        say('native encoder stopped')


class Rsi(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def answer(self, code, data):
        body = json.dumps({'status': 'ok' if code < 300 else 'error', 'data': data}).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def find(self):
        parts = self.path[len(BASE):].split('/') if self.path.startswith(BASE) else ['']
        items = DATA.get(parts[0])
        if items is None:
            return None, None
        return items, next((i for i in items if i['id'] == parts[1]), False) if len(parts) > 1 else None

    def do_GET(self):
        with lock:
            items, item = self.find()
            self.answer(200, items if item is None else item) if items is not None and item is not False else self.answer(404, None)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))).decode())
        with lock:
            items, item = self.find()
            say('POST', self.path[len(BASE):], json.dumps(body))
            if items is None or item is False:
                return self.answer(404, None)
            if item is None:
                item = {'id': '11111111-aaaa-4bbb-8ccc-00000000000%d' % (len(items) + 4), 'internalIdentifier': '33'}
                item['uri'] = uri('renderingSurfaces', item['id'])
                items.append(item)
            for key, value in body.items():
                if key in ('display', 'streamParameters') and isinstance(value, str):
                    kind, name = ('displays', 'navi-kombi-display') if key == 'display' else ('streamParameters', 'navi-kombi-streamparameters')
                    value = ref(kind, name) if value == uri(kind) else value
                rising = key == 'resync' and value and not item.get('resync')
                item[key] = value
                if rising:
                    say('resync edge')
                    follow(True)
            follow()
            self.answer(200, item)

    def do_DELETE(self):
        with lock:
            items, item = self.find()
            say('DELETE', self.path)
            items.remove(item)
            follow()
            self.answer(200, None)


class Renderer(BaseHTTPRequestHandler):
    """Map renderer service with one steering wheel event per second."""
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.headers.get('Upgrade'):
            self.connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            say('wheel subscription', self.path, 'Host', self.headers.get('Host'))
            while self.path.endswith('discreteInputs'):
                time.sleep(1)
                body = b'{"type":"data","data":{"relativeSteps":1}}'
                try:
                    self.connection.sendall(bytes([0x81, len(body)]) + body)
                except OSError:
                    break
            else:
                time.sleep(3600)
            self.close_connection = True
            return
        body = b'{"status":"ok","data":[]}'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    address_family = socket.AF_INET6 if ':' in HOST else socket.AF_INET
    allow_reuse_address = True


def factory():
    """Follow the real display service of the head unit, like MS-S does. Create the three native resources first."""
    import urllib.request

    def ask(path, body=None):
        request = urllib.request.Request('http://%s:49600%s' % ('[%s]' % HOST if ':' in HOST else HOST, path),
                                         json.dumps(body).encode() if body else None, {'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=3) as answer:
            return json.loads(answer.read().decode()).get('data')

    def create(collection, **body):
        ask(BASE + collection, body)
        return ask(BASE + collection)[0]['uri']
    while True:
        try:
            ask(BASE + 'displays')
            break
        except OSError:
            time.sleep(.2)
    display = create('displays', name='navi-kombi-display')
    stream = create('streamParameters', name='navi-kombi-streamparameters', ip='ff14::2:4', port=42800, framerate=10, resync=False)
    create('renderingSurfaces', name='navi-kombi-renderingsurface', display=display, streamParameters=stream, topLeftX=0, topLeftY=0, width=1280, height=480)
    say('native resources', ask(BASE + 'renderingSurfaces'))
    while True:
        surfaces = ask(BASE + 'renderingSurfaces')
        with lock:
            if surfaces != DATA['renderingSurfaces']:
                say('surfaces', json.dumps(surfaces))
            DATA['renderingSurfaces'] = surfaces
            follow()
        time.sleep(.1)


def quit(*_):
    if encoder[0]:
        encoder[0].kill()
    os._exit(0)


signal.signal(signal.SIGTERM, quit)
threading.Thread(target=Server((HOST, 49500), Renderer).serve_forever, daemon=True).start()
say('ready on', HOST)
if 'factory' in sys.argv:
    factory()
follow(True)
Server((HOST, 49600), Rsi).serve_forever()
