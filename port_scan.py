"""192.168.2.1 のTCP/UDPポートを調べる。TCPは接続のみ、UDPは1バイト送ってICMP到達不能かどうかを見る。"""
import socket, concurrent.futures as cf, sys

HOST = "192.168.2.1"

def tcp(port):
    s = socket.socket(); s.settimeout(0.5)
    try:
        s.connect((HOST, port)); return port
    except Exception: return None
    finally: s.close()

def udp(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.6)
    try:
        s.connect((HOST, port)); s.send(b"\x00")
        try:
            d = s.recv(2048); return (port, "reply", d[:32].hex())
        except socket.timeout: return (port, "open|filtered", "")
        except ConnectionResetError: return None   # ICMP port unreachable -> closed
    except Exception as e: return (port, "err", str(e))
    finally: s.close()

if __name__ == "__main__":
    with cf.ThreadPoolExecutor(200) as ex:
        t = sorted(p for p in ex.map(tcp, range(1, 65536)) if p)
    print("TCP open:", t)
    hi = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    with cf.ThreadPoolExecutor(64) as ex:
        u = [r for r in ex.map(udp, range(1, hi)) if r]
    print(f"UDP not-closed (1..{hi-1}): {len(u)}")
    for r in u[:80]: print("  ", r)
