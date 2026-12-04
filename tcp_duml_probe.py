"""TCP 7878 に DUML の Version Inquiry (set 0x00 / cmd 0x01、読み取りのみ) を送り、返答と自発送信を記録する。"""
import socket, time, pathlib
import duml

OUT = pathlib.Path(__file__).with_name("tcp_duml_log.txt")
PC = 10  # sender type PC
log = []
def L(s): print(s); log.append(s)

s = socket.create_connection(("192.168.2.1", 7878), 3); s.settimeout(0.3)
buf = b""; raw_total = 0
def pump(sec):
    global buf, raw_total
    t = time.time()
    while time.time() - t < sec:
        try:
            d = s.recv(65536)
            if not d: L("closed by peer"); return False
            raw_total += len(d); buf += d
            if raw_total <= 4096: L(f"  raw {d[:96].hex()}")
            frames, buf = duml.parse_stream(buf)
            for f in frames:
                L(f"  <- ok={f['ok']} snd={f['sender']:#04x} rcv={f['receiver']:#04x} type={f['cmd_type']:#04x} "
                  f"set={f['cmd_set']:#04x} id={f['cmd_id']:#04x} pl={f['payload'][:48].hex()} {f['payload'][2:18]!r}")
        except socket.timeout: pass
    return True

seq = 0x100
for rcv_type, name in [(1, "camera"), (4, "gimbal"), (7, "wifi"), (0, "any")]:
    seq += 1
    pkt = duml.build(PC, rcv_type, seq, 0x00, 0x01)
    L(f"-> version inquiry to {name}: {pkt.hex()}")
    s.sendall(pkt)
    if not pump(1.5): break
L(f"total raw bytes received: {raw_total}")
OUT.write_text("\n".join(log), encoding="utf-8")
