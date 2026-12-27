#!/usr/bin/env python3
"""Stand-in for the injected receiver with a connected iPhone. Runs as the CarPlay service user.

--connected follows /sim/phone.on: while the file exists, 30 H.264 access units per second go to the worker."""
import os
import socket
import struct
import threading
import time

VIDEO, ZOOM = '/run/hmiplus-carplay/video.sock', '/dev/shm/mib3zoom.sock'


def say(*words):
    print('%.2f [phone]' % time.time(), *words, flush=True)


def units(path):
    data = open(path, 'rb').read()
    starts, at = [], data.find(b'\0\0\0\1\x09')      # every access unit starts with a delimiter
    while at >= 0:
        starts.append(at)
        at = data.find(b'\0\0\0\1\x09', at + 5)
    return [data[a:b] for a, b in zip(starts, starts[1:] + [len(data)])]


def zoom():
    if os.path.exists(ZOOM):
        os.unlink(ZOOM)
    server = socket.socket(socket.AF_UNIX)
    server.bind(ZOOM)
    server.listen(8)
    closed = False
    def serve(client, once):
        while True:
            line = client.recv(64)
            if not line:
                return
            say('control', line)
            if once and line[:1] in b'+-':      # the CarPlay service restarts after the first wheel step
                client.close()
                return
    while True:
        client, _ = server.accept()
        threading.Thread(target=serve, args=(client, not closed), daemon=True).start()
        closed = True


threading.Thread(target=zoom, daemon=True).start()
clip = units('/sim/phone.h264')
say('uid', os.getuid(), 'access units', len(clip))
sequence = 0
while True:
    if not os.path.exists('/sim/phone.on'):
        time.sleep(.05)
        continue
    video = socket.socket(socket.AF_UNIX)
    try:
        video.connect(VIDEO)
    except OSError as error:
        time.sleep(.25)
        continue
    say('video connected')
    index, due = 0, time.time()
    try:
        while os.path.exists('/sim/phone.on'):
            unit = clip[index % len(clip)]
            video.sendall(struct.pack('<IIQ', 0x4d334331, len(unit), sequence) + unit)
            index, sequence, due = index + 1, sequence + 1, due + 1 / 30
            try:
                if b'K' in video.recv(64, socket.MSG_DONTWAIT):
                    say('keyframe requested')
                    index = 0
            except BlockingIOError:
                pass
            time.sleep(max(0, due - time.time()))
    except OSError as error:
        say('video lost', error)
    video.close()
    say('video closed')
