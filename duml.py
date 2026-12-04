"""DJI DUML フレームの組み立て/分解。CRC は o-gs/dji-firmware-tools と同じ方式
(CRC8: 反転多項式0x8C 初期値0x77 / CRC16: 反転多項式0x8408 初期値0x3692)。"""
import struct

def _crc8(data, crc=0x77):
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    return crc

def _crc16(data, crc=0x3692):
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc

def build(sender, receiver, seq, cmd_set, cmd_id, payload=b"", cmd_type=0x40, ver=1):
    """sender/receiver は (type | index<<5) の1バイト。cmd_type 0x40=要応答リクエスト。"""
    length = 13 + len(payload)
    hdr = bytearray([0x55]) + struct.pack("<H", length | (ver << 10))
    hdr.append(_crc8(hdr))
    body = hdr + bytes([sender, receiver]) + struct.pack("<H", seq) + bytes([cmd_type, cmd_set, cmd_id]) + payload
    return bytes(body + struct.pack("<H", _crc16(body)))

def parse_stream(buf):
    """バッファから DUML フレームを取り出す。(frames, 残りバッファ) を返す。"""
    out = []
    while True:
        i = buf.find(b"\x55")
        if i < 0: return out, b""
        buf = buf[i:]
        if len(buf) < 4: return out, buf
        length = struct.unpack("<H", buf[1:3])[0] & 0x3FF
        if _crc8(buf[:3]) != buf[3] or length < 13:
            buf = buf[1:]; continue
        if len(buf) < length: return out, buf
        f = buf[:length]; buf = buf[length:]
        ok = _crc16(f[:-2]) == struct.unpack("<H", f[-2:])[0]
        out.append(dict(ok=ok, sender=f[4], receiver=f[5], seq=struct.unpack("<H", f[6:8])[0],
                        cmd_type=f[8], cmd_set=f[9], cmd_id=f[10], payload=f[11:-2], raw=f))
