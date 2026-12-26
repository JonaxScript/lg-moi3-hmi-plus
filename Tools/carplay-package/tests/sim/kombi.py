#!/usr/bin/env python3
"""Stand-in for the digital cockpit: receives the multicast stream and records who sends it."""
import json
import os
import socket
import struct
import time

s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
s.bind(('::', 42800))
s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_JOIN_GROUP, socket.inet_pton(socket.AF_INET6, 'ff14::2:4') + struct.pack('@I', socket.if_nametoindex('eth0.3')))
s.settimeout(.1)
seen, ports, due, last, lost, sessions, sequence = {}, {}, 0, {}, 0, 0, None
while True:
    try:
        data, peer = s.recvfrom(65536)
        source = 'native' if struct.unpack('>I', data[8:12])[0] == 111 else 'carplay'
        seen[source] = seen.get(source, 0) + 1
        ports.setdefault(source, set()).add(peer[1])
        if source == 'carplay':
            number = struct.unpack('>H', data[2:4])[0]
            if time.time() - last.get(source, 0) > 1:      # a new takeover: one recording each
                sessions += 1
                stream = open('/sim/cluster%d.ts' % sessions, 'wb', 0)
            elif number != (sequence + 1) & 0xffff:
                lost += 1
            sequence = number
            stream.write(data[12:])
        last[source] = time.time()
    except socket.timeout:
        pass
    if time.time() > due:
        due = time.time() + .1
        with open('/sim/kombi.tmp', 'w') as f:
            json.dump(dict(seen=seen, last=last, lost=lost, sessions=sessions, ports={k: sorted(v) for k, v in ports.items()}), f)
        os.rename('/sim/kombi.tmp', '/sim/kombi.json')
