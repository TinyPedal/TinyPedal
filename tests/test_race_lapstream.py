import importlib.util
import json
from pathlib import Path
import struct
import unittest


spec = importlib.util.spec_from_file_location(
    'lapstream', Path(__file__).parents[1] / 'tinypedal/adapter/lmu_lapstream.py')
stream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stream)


class Socket:
    def __init__(self, data):
        self.data = data
        self.sent = b''

    def recv(self, count):
        # Also exercise partial socket reads.
        count = min(count, 7)
        data, self.data = self.data[:count], self.data[count:]
        return data

    def sendall(self, data):
        self.sent += data


def frame(payload, opcode=1, final=True):
    first = (128 if final else 0) | opcode
    size = len(payload)
    if size < 126:
        return bytes((first, size)) + payload
    return bytes((first, 126)) + struct.pack('!H', size) + payload


class NativeStreamTests(unittest.TestCase):
    def test_selects_slot_and_rejects_invalid_values(self):
        body = [dict(slotID=0, currentLapsCompleted=0, calculatedRaceLaps=9.60940933227539),
                dict(slotID=1, currentLapsCompleted=0, calculatedRaceLaps=-1),
                dict(slotID=2, currentLapsCompleted=0, calculatedRaceLaps=float('nan'))]
        result = stream.lap_estimates(dict(topic='LiveStandings', body=body))
        self.assertEqual(result, {0: (0, 9.60940933227539)})
        self.assertIsNone(stream.lap_estimates(dict(topic='SessionInfo', body={})))

    def test_snapshot_freshness_and_vehicle_matching(self):
        snapshot = (10, {0: (0, 9.6), 1: (1, 8.2)})
        self.assertEqual(stream.native_laps(snapshot, 0, 0, 12), 9.6)
        self.assertIsNone(stream.native_laps(snapshot, 0, 0, 14))
        self.assertIsNone(stream.native_laps(snapshot, 0, 1, 12))
        self.assertIsNone(stream.native_laps(snapshot, 3, 0, 12))
        self.assertIsNone(stream.native_laps((), 0, 0, 12))

    def test_fragmented_message_with_ping(self):
        payload = json.dumps(dict(topic='LiveStandings', body=[])).encode()
        sock = Socket(frame(payload[:10], final=False) + frame(b'ping', 9)
                      + frame(payload[10:], 0) + frame(b'', 8))
        self.assertEqual(list(stream.read_messages(sock)), [dict(topic='LiveStandings', body=[])])
        self.assertEqual(sock.sent[0], 138)  # masked client pong
        self.assertTrue(sock.sent[1] & 128)

    def test_extended_length_message(self):
        payload = json.dumps(dict(body='x' * 200)).encode()
        self.assertEqual(list(stream.read_messages(Socket(frame(payload) + frame(b'', 8)))),
                         [dict(body='x' * 200)])

    def test_oversized_message_and_broken_connection(self):
        with self.assertRaises(ValueError):
            next(stream.read_messages(Socket(bytes((129, 127)) + struct.pack('!Q', stream.MAX_MESSAGE + 1))))
        with self.assertRaises(ConnectionError):
            next(stream.read_messages(Socket(b'')))


if __name__ == '__main__':
    unittest.main()
