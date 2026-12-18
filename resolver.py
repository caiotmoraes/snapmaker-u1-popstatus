"""Resolve the PopStatus IPv4 record on the local mDNS link."""
import socket
import struct
import time


def resolve():
    name = b"\x09PopStatus\x05local\x00"
    query = struct.pack("!6H", 1193, 0, 1, 0, 0, 0) + name + struct.pack("!HH", 1, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(query, ("224.0.0.251", 5353))
        end = time.monotonic() + 3
        while time.monotonic() < end:
            sock.settimeout(max(.01, end - time.monotonic()))
            data, peer = sock.recvfrom(9000)
            if peer[1] == 5353 and data[:2] == query[:2] and name.lower() in data.lower():
                # The accessory identity is checked again over WebSocket.
                return peer[0]
    raise TimeoutError("PopStatus não respondeu por mDNS")
