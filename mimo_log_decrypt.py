"""Mimo の CSDK ログ (files/LOG/CSDK/Logs/*_sand1.log) を復号する。
libdjibase.so の dji::base::EncryptMMapFileLogger::write の解析結果:
  レコード = 12 77 45 00 | u32 長さ | 本文 (先頭 len//4 ワードを XXTEA で暗号化、鍵 = 34,56,24,69)
  py -3.14 mimo_log_decrypt.py IN.log [OUT.txt]
"""
import struct, sys

KEY = (0x34, 0x56, 0x24, 0x69)
DELTA = 0x9E3779B9
M = 0xFFFFFFFF

def xxtea_decrypt(v, k=KEY):
    n = len(v)
    if n < 2: return v
    rounds = 6 + 52 // n
    s = (rounds * DELTA) & M
    y = v[0]
    while rounds:
        e = (s >> 2) & 3
        for p in range(n - 1, -1, -1):
            z = v[p - 1] if p > 0 else v[n - 1]
            mx = (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4))) ^ ((s ^ y) + (k[(p & 3) ^ e] ^ z))
            v[p] = (v[p] - mx) & M
            y = v[p]
        s = (s - DELTA) & M
        rounds -= 1
    return v

def records(buf):
    i = 0
    while True:
        i = buf.find(b"\x12\x77\x45\x00", i)
        if i < 0 or i + 8 > len(buf): return
        n = struct.unpack_from("<I", buf, i + 4)[0]
        body = bytearray(buf[i + 8:i + 8 + n])
        if n == 0 or n > 1 << 20 or len(body) < n: i += 4; continue
        w = n // 4
        if w >= 2:
            v = xxtea_decrypt(list(struct.unpack_from(f"<{w}I", body)))
            struct.pack_into(f"<{w}I", body, 0, *v)
        yield bytes(body)
        i += 8 + n

if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    out = open(sys.argv[2], "w", encoding="utf-8") if len(sys.argv) > 2 else sys.stdout
    for r in records(data):
        out.write(r.decode("utf-8", "replace").rstrip("\n") + "\n")
