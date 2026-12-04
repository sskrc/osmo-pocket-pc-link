"""初代 Osmo Pocket (Wireless Module) の Wi-Fi UDP データリンク (192.168.2.1:9004)。

プロトコルの形は DJI 共通の UDP データリンク。ハンドシェイク・ACK・コマンドの載せ方・ライブビュー開始手順は
MIT ライセンスの osmo-client (https://github.com/luisreysan/osmo-client, camlink/datalink.py, protocol.py)
の解析結果を参考に自前で書いたもの。ハンドシェイク本体は DJI Mimo 2.13 が実際に送るものと一致する。

  py -3.14 osmo_link.py [秒数] [mode]   mode = hb (初代 Pocket の映像開始, 既定) | pocket | nano | none
"""
import socket, struct, random, time, threading, collections, sys, pathlib
import duml

POCKET = ("192.168.2.1", 9004)
SEQ_STEP = 8
ACK_INTERVAL = 0.025
PRESENCE_INTERVAL = 1.0
RESEND_AFTER = 0.3

# osmo-client protocol.py の値
ADDR_APP, ADDR_CAMERA, ADDR_GIMBAL, ADDR_GIMBAL_APP = 0x02, 0x01, 0x04, 0x03
ADDR_ENCODER_1, ADDR_ENCODER_2, ADDR_LIVEVIEW, ADDR_LIVEVIEW_POCKET = 0x28, 0x48, 0x41, 0x08
FLAG_REQUEST, FLAG_WRITE = 0x40, 0x80

def _app_record(gap, tail):
    return b"\x00APP" + bytes(gap) + b"\x02" + bytes(8) + b"\x02\x08" + bytes(tail)
REGISTER_PAYLOAD = _app_record(38, 11)
APP_INFO_REPLY = _app_record(37, 10)
ENCODER_REGISTER = bytes.fromhex("170046237c415050000000000002")
KEYFRAME_REQ = bytes((0, 4, 2, 0, 0, 0, 0, 0, 0, 0))

def _xor(b):
    x = 0
    for v in b: x ^= v
    return x

def link_packet(kind, session, seq, body):
    head = struct.pack("<HHHB", 0x8000 | ((8 + len(body)) & 0x3FFF), session, seq, kind)
    return head + bytes((_xor(head),)) + body

def handshake_body(base_seq):
    body = struct.pack("<H", base_seq)
    for a, b in ((100, 100), (256, 400), (20, 100)):
        body += struct.pack("<HHHHBH", a, b, 1472, 20, 0, 100)
    return body + bytes((1, 1, 4, 1, 2))

def ack_body(video, data, extra):
    return b"".join(struct.pack("<HH4x", c, c) for c in (video, data, extra)) + bytes(2)


class OsmoLink:
    def __init__(self, on_video=None, on_duml=None, mode="hb", log=print):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.sock.bind(("0.0.0.0", 0)); self.sock.settimeout(0.25)
        self.session = random.randrange(0x1000, 0xFFFE)
        self.base_seq = random.randrange(0x1000, 0xF000) & 0xFFF8
        self.link_seq = 0; self.data_seq = 0; self.data_count = 0; self.msg_seq = 0xA000
        self.cursors = [0, self.base_seq, self.base_seq]
        self.on_video, self.on_duml, self.mode, self.log = on_video, on_duml, mode, log
        self.stats = collections.Counter()
        self.lock = threading.Lock()
        self.unacked = []; self.acked = -1
        self.stopped = threading.Event(); self.ready = threading.Event()
        self.video_at = 0.0

    # ---------- 送信 ----------
    def _send_link(self, kind, body):
        with self.lock:
            self.sock.sendto(link_packet(kind, self.session, self.link_seq, body), POCKET)
            self.link_seq = (self.link_seq + SEQ_STEP) & 0xFFFF

    def _send_frame(self, frame):
        with self.lock:
            seq = self.data_seq
            routing = struct.pack("<HH4xBB2x", (seq - SEQ_STEP) & 0xFFFF, seq, self.data_count & 0xFF, 1)
            pkt = link_packet(5, self.session, seq, routing + frame)
            self.sock.sendto(pkt, POCKET)
            self.unacked.append((seq, pkt, time.monotonic())); del self.unacked[:-256]
            self.data_seq = (seq + SEQ_STEP) & 0xFFFF
            self.data_count = (self.data_count + 1) & 0xFF

    def send_duml(self, receiver, cmd_set, cmd_id, payload=b"", flags=FLAG_REQUEST):
        with self.lock:
            s = self.msg_seq; self.msg_seq = (s + 1) & 0xFFFF
        self._send_frame(duml.build(ADDR_APP, receiver, s, cmd_set, cmd_id, payload, flags))
        return s

    def _answer(self, f):
        if (f["cmd_set"], f["cmd_id"]) == (0x00, 0x81): pl = APP_INFO_REPLY
        elif (f["cmd_set"], f["cmd_id"]) == (0x00, 0x88) and f["payload"][:1] == b"\x19": pl = bytes.fromhex("1a00000000")
        else: pl = b"\x00"
        self._send_frame(duml.build(ADDR_APP, f["sender"], f["seq"], f["cmd_set"], f["cmd_id"], pl, 0x80))

    def _resend(self):
        with self.lock:
            if self.unacked and time.monotonic() - self.unacked[0][2] > RESEND_AFTER:
                now = time.monotonic()
                for i, (seq, pkt, _) in enumerate(self.unacked):
                    self.sock.sendto(pkt, POCKET); self.unacked[i] = (seq, pkt, now)
                self.stats["resent"] += len(self.unacked)

    # ---------- セッション ----------
    def _handshake(self):
        body = handshake_body(self.base_seq)
        for _ in range(30):
            self._send_link(0, body)
            end = time.monotonic() + 0.35
            while time.monotonic() < end:
                try: d, _ = self.sock.recvfrom(65535)
                except socket.timeout: break
                if len(d) >= 8 and d[6] == 0:
                    self.link_seq = self.data_seq = (self.base_seq + SEQ_STEP) & 0xFFFF
                    self._seq_from_status(); return
        raise RuntimeError("Pocket did not answer the handshake (PC が Pocket の Wi-Fi に繋がっているか確認)")

    def _seq_from_status(self):
        end = time.monotonic() + 2.0
        while time.monotonic() < end:
            try: d, _ = self.sock.recvfrom(65535)
            except socket.timeout: continue
            if len(d) == 34 and d[6] == 1:
                self.data_seq = (struct.unpack_from("<H", d, 8)[0] + SEQ_STEP) & 0xFFFF; return

    def _start_live_view(self):
        if self.mode == "pocket":
            steps = [(ADDR_ENCODER_2, 0x00, 0x81, APP_INFO_REPLY, FLAG_WRITE),
                     (ADDR_ENCODER_1, 0x00, 0x88, ENCODER_REGISTER, FLAG_REQUEST),
                     (ADDR_GIMBAL_APP, 0x03, 0xDA, bytes.fromhex("05ffffffff"), FLAG_REQUEST),
                     (ADDR_CAMERA, 0x02, 0x68, b"\x08", FLAG_REQUEST),
                     (ADDR_LIVEVIEW_POCKET, 0x09, 0xA8, KEYFRAME_REQ, FLAG_REQUEST)]
        elif self.mode == "nano":
            steps = [(ADDR_CAMERA, 0x00, 0x81, REGISTER_PAYLOAD, FLAG_REQUEST),
                     (ADDR_CAMERA, 0x02, 0x09, bytes(10) + b"\x03", FLAG_REQUEST),
                     (ADDR_LIVEVIEW, 0x09, 0xA8, KEYFRAME_REQ, FLAG_REQUEST)]
        else:
            steps = []
        for rcv, cs, ci, pl, fl in steps:
            self.send_duml(rcv, cs, ci, pl, fl); time.sleep(0.03)

    def _ack_loop(self):
        while not self.stopped.is_set():
            try: self._send_link(4, ack_body(*self.cursors)); self._resend()
            except OSError: pass
            time.sleep(ACK_INTERVAL)

    def send_heartbeat(self, running_state=0):
        """Mimo の HeartbeatLogic と同じアプリ心拍 (0x00/0x00 → カメラ, [datalink_type=1(WiFi), 状態])。
        初代 Pocket はこれを受けている間だけ 1280x720 H.264 を type 2 で送ってくる。状態 0 = 前面。"""
        s = running_state & 3
        self.send_duml(ADDR_CAMERA, 0x00, 0x00, bytes((1, ((s & 1) << 5) | (s << 6) & 0xFF)))

    def _presence_loop(self):
        if self.mode == "hb": self.send_heartbeat()
        while not self.stopped.wait(PRESENCE_INTERVAL):
            if self.mode == "hb":
                try: self.send_heartbeat()
                except OSError: pass
            elif self.mode == "pocket":
                try: self.send_duml(ADDR_ENCODER_1, 0x00, 0x88, ENCODER_REGISTER)
                except OSError: pass

    def _receive(self):
        self.sock.settimeout(0.05)
        while not self.stopped.is_set():
            try: d, _ = self.sock.recvfrom(65535)
            except socket.timeout: continue
            except OSError: break
            if len(d) < 20: continue
            seq, kind = struct.unpack_from("<H", d, 4)[0], d[6]
            self.stats[f"type{kind}"] += 1
            now = time.monotonic()
            if kind == 2:
                self.cursors[0] = seq; self.video_at = now
                self.stats["video_bytes"] += len(d) - 20
                if self.on_video: self.on_video(d[20:], d[16], seq)
                continue
            if kind == 1 and len(d) >= 34:
                if now - self.video_at > 0.5: self.cursors[0] = struct.unpack_from("<H", d, 10)[0]
                self.cursors[1] = struct.unpack_from("<H", d, 18)[0]
                self.cursors[2] = struct.unpack_from("<H", d, 26)[0]
                if self.cursors[2] != self.acked:
                    self.acked = self.cursors[2]
                    with self.lock:
                        for i, (s, _, _) in enumerate(self.unacked):
                            if s == self.acked: self.unacked = self.unacked[i + 1:]; break
            elif kind == 3:
                self.cursors[1] = seq
            frames, _ = duml.parse_stream(d[8:])
            for f in frames:
                self.stats["duml"] += 1
                if f["cmd_type"] & 0xC0 == 0x40: self._answer(f)
                if self.on_duml: self.on_duml(f)

    def run(self):
        try:
            self._handshake()
            threading.Thread(target=self._ack_loop, daemon=True).start()
            self._start_live_view()
            threading.Thread(target=self._presence_loop, daemon=True).start()
            self.ready.set()
            self._receive()
        finally:
            self.stopped.set(); self.sock.close()

    def start(self):
        th = threading.Thread(target=self.run, daemon=True); th.start()
        self.ready.wait(5); return th

    def stop(self): self.stopped.set()

    # ---------- ジンバル ----------
    def gimbal_speed(self, yaw=0.0, roll=0.0, pitch=0.0):
        """度/秒で速度指令 (0x04/0x0C)。pitch は正で下向き。0.1秒ほどで効果が切れるので連続送信する。"""
        v = [max(-1800, min(1800, int(x * 10))) for x in (yaw, roll, pitch)]
        self.send_duml(ADDR_GIMBAL, 0x04, 0x0C, struct.pack("<hhhB", *v, 0x80), flags=0x00)


if __name__ == "__main__":
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    mode = sys.argv[2] if len(sys.argv) > 2 else "hb"
    out = pathlib.Path(__file__).with_name("capture") / f"live_{mode}.raw"; out.parent.mkdir(exist_ok=True)
    fp = open(out, "wb"); groups = collections.Counter()
    seen = collections.Counter(); samples = {}
    def on_duml(f):
        k = (f["sender"], f["receiver"], f["cmd_type"], f["cmd_set"], f["cmd_id"]); seen[k] += 1
        samples.setdefault(k, f["payload"][:32].hex())
    link = OsmoLink(on_video=lambda b, g, s: (fp.write(b), groups.update([g])), on_duml=on_duml, mode=mode)
    th = link.start(); time.sleep(secs); link.stop(); th.join(1); fp.close()
    print("stats:", dict(link.stats), "raw bytes:", out.stat().st_size)
    for k, n in seen.most_common(20):
        print("  %02x->%02x t=%02x %02x/%02x x%d  %s" % (*k, n, samples[k]))
