"""Read LMU's native race-lap estimates from its local UI stream."""

import base64
import hashlib
import json
import logging
import math
import os
import socket
import struct
import threading
from time import monotonic

logger = logging.getLogger(__name__)
MAX_MESSAGE = 2 * 1024 * 1024


def lap_estimates(message):
    """Keep vehicle slot IDs: the focused/spectated car need not be the player."""
    if (not isinstance(message, dict) or message.get('topic') != 'LiveStandings'
            or not isinstance(message.get('body'), list)):
        return None
    result = {}
    for entry in message['body']:
        if not isinstance(entry, dict):
            continue
        value = entry.get('calculatedRaceLaps')
        slot = entry.get('slotID')
        laps = entry.get('currentLapsCompleted')
        if (isinstance(slot, int) and isinstance(laps, int)
                and isinstance(value, (float, int)) and not isinstance(value, bool)
                and math.isfinite(value) and 0 < value < 999999):
            result[slot] = (laps, float(value))
    return result


def native_laps(snapshot, slot, completed, now=None):
    """Reject disconnected, old, or mismatched-lap snapshots."""
    if not snapshot:
        return None
    timestamp, entries = snapshot
    age = (monotonic() if now is None else now) - timestamp
    if not 0 <= age <= 3:
        return None
    entry = entries.get(slot)
    if entry is None or entry[0] != completed:
        return None
    return entry[1]


def receive_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError('LMU closed the UI stream')
        data.extend(chunk)
    return bytes(data)


def send_frame(sock, payload, opcode=1):
    mask = os.urandom(4)
    size = len(payload)
    header = bytes((0x80 | opcode, 0x80 | size)) if size < 126 else bytes((0x80 | opcode, 0xfe)) + struct.pack('!H', size)
    sock.sendall(header + mask + bytes(value ^ mask[i % 4] for i, value in enumerate(payload)))


def read_messages(sock):
    """Bounded WebSocket reader supporting fragmentation and server pings."""
    payload = bytearray()
    active = False
    while True:
        first, second = receive_exact(sock, 2)
        opcode, final = first & 15, first & 128
        if first & 0x70 or second & 128:
            raise ValueError('Unsupported WebSocket frame')
        size = second & 127
        if size == 126:
            size = struct.unpack('!H', receive_exact(sock, 2))[0]
        elif size == 127:
            size = struct.unpack('!Q', receive_exact(sock, 8))[0]
        if size > MAX_MESSAGE or len(payload) + size > MAX_MESSAGE:
            raise ValueError('Oversized LMU UI message')
        data = receive_exact(sock, size)
        if opcode == 8:
            return
        if opcode in (9, 10):
            if not final or size > 125:
                raise ValueError('Invalid WebSocket control frame')
            if opcode == 9:
                send_frame(sock, data, 10)
            continue
        if opcode == 1 and not active:
            active = True
        elif opcode != 0 or not active:
            raise ValueError('Unexpected WebSocket message')
        payload.extend(data)
        if final:
            yield json.loads(payload.decode('utf-8'))
            payload.clear()
            active = False


class RaceLapStream:
    def __init__(self, dataset):
        self.dataset = dataset
        self.config = {}
        self.event = threading.Event()
        self.thread = None
        self.sock = None

    def start(self):
        if self.thread is not None or not self.config.get('enable_restapi_access', False):
            return
        self.event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.event.set()
        sock = self.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self.thread is not None:
            self.thread.join()
        self.thread = None
        self.dataset.nativeRaceLaps = ()

    def run(self):
        while not self.event.is_set():
            try:
                self.connect()
            except (OSError, ValueError, KeyError, TypeError) as error:
                logger.debug('LMU lap stream unavailable: %s', error)
            finally:
                self.dataset.nativeRaceLaps = ()
                if self.sock is not None:
                    self.sock.close()
                self.sock = None
            self.event.wait(1)

    def connect(self):
        host = self.config['url_host']
        port = int(self.config['url_port']) + 1
        self.sock = sock = socket.create_connection((host, port), timeout=2)
        key = base64.b64encode(os.urandom(16)).decode('ascii')
        request = (f'GET /websocket/ui HTTP/1.1\r\nHost: {host}:{port}\r\n'
                   f'Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n'
                   'Sec-WebSocket-Version: 13\r\n\r\n')
        sock.sendall(request.encode('ascii'))
        response = bytearray()
        while not response.endswith(b'\r\n\r\n'):
            if len(response) > 16384:
                raise ValueError('Oversized WebSocket handshake')
            response.extend(receive_exact(sock, 1))
        lines = response.decode('ascii').split('\r\n')
        headers = {name.lower(): value.strip() for line in lines[1:] if ':' in line
                   for name, value in [line.split(':', 1)]}
        accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest()).decode('ascii')
        if ' 101 ' not in lines[0] or headers.get('sec-websocket-accept', '') != accept:
            raise ValueError('LMU rejected WebSocket upgrade')
        send_frame(sock, b'{"messageType":"SUB","topic":"LiveStandings"}')
        for message in read_messages(sock):
            if self.event.is_set():
                return
            estimates = lap_estimates(message)
            if estimates is not None:
                self.dataset.nativeRaceLaps = (monotonic(), estimates)
