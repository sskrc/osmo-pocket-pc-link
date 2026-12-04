"""DJI Wi-Fi UDP (192.168.2.1:9003) にハンドシェイクだけ送り、返ってきたパケットを記録する。
DUMLコマンドは送らない。プロトコルは samuelsadok/dji_protocol (Mavic Pro) を参考。
"""
import socket, struct, time, random, sys, collections, pathlib

DRONE = ("192.168.2.1", 9003)
LOCAL_PORT = 12346
OUT = pathlib.Path(__file__).with_name("udp_probe_log.txt")

def xor7(b):
    x = 0
    for v in b[:7]: x ^= v
    return x

def handshake(session, seed):
    # Mavic Pro の 48 バイトハンドシェイクのボディをそのまま使い、session/seed だけ差し替える
    body = bytes.fromhex(
        "30803add00000057d0e96400640" "0c005"
        "1400000a00640064" "00c005140000640014006400c00514000064000101040a02")
    p = bytearray(body)
    struct.pack_into("<H", p, 2, session)
    struct.pack_into("<H", p, 8, seed)
    p[7] = xor7(p)
    return bytes(p)

def main(listen_only=3.0, after=6.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", LOCAL_PORT)); s.settimeout(0.2)
    log = []
    def rec(tag, data, addr):
        ln = struct.unpack("<H", data[:2])[0] & 0x7fff if len(data) >= 2 else -1
        typ = data[6] if len(data) > 6 else -1
        seq = data[4] | data[5] << 8 if len(data) > 5 else -1
        okx = len(data) >= 8 and xor7(data) == data[7]
        log.append(f"{time.time():.3f} {tag} {addr} len={len(data)} hdrlen={ln} type={typ} seq={seq} xor_ok={okx} {data[:64].hex()}")

    t0 = time.time()
    while time.time() - t0 < listen_only:          # まず受動的に聞く
        try: d, a = s.recvfrom(65535); rec("passive", d, a)
        except socket.timeout: pass

    session = random.randint(0x100, 0xfffe); seed = random.randint(0, 0xffff) & ~7
    hs = handshake(session, seed)
    log.append(f"SEND handshake session={session:#06x} seed={seed:#06x} {hs.hex()}")
    s.sendto(hs, DRONE)
    t0 = time.time(); last_hs = t0
    while time.time() - t0 < after:
        try: d, a = s.recvfrom(65535); rec("rx", d, a)
        except socket.timeout: pass
        if time.time() - last_hs > 1.5 and not any(" rx " in l for l in log):
            s.sendto(hs, DRONE); last_hs = time.time(); log.append("RESEND handshake")
    counts = collections.Counter(l.split(" type=")[1].split()[0] for l in log if " rx " in l)
    log.append(f"summary rx by type: {dict(counts)}")
    OUT.write_text("\n".join(log), encoding="utf-8")
    print("\n".join(log[:40])); print("..."); print(log[-1]); print("saved", OUT)

if __name__ == "__main__":
    main()
