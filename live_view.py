"""初代 Osmo Pocket のライブ映像を PC に表示し、キーボードでジンバルを動かす。
  py -3.14 live_view.py            (PC を Pocket の Wi-Fi に繋いでから実行)
  py -3.14 live_view.py --record out.h264   (受信した H.264 をそのまま保存)
  py -3.14 live_view.py --clock    (遅延測定: 画面に時計を出す。カメラをこのウィンドウに向ける)

キー: W/S = ピッチ上/下, A/D = ヨー左/右, Q/E = ロール, Shift 相当で速く: 大文字
      C = 中央へ戻す, Space = 停止, Esc / X = 終了
"""
import sys, time, threading, struct, collections
import av, cv2, numpy as np
from osmo_link import OsmoLink

record = None
if "--record" in sys.argv: record = open(sys.argv[sys.argv.index("--record") + 1], "wb")
clock_mode = "--clock" in sys.argv
auto_exit = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 0   # テスト用: N 秒で終了し最後の画面を保存
t_start = time.time()

# ---------- 受信 → デコード ----------
chunks = collections.deque()
got = threading.Event()
def on_video(payload, _group, _seq):
    chunks.append((time.perf_counter(), payload)); got.set()
    if record: record.write(payload)

pos = {}
def on_duml(f):
    if f["sender"] & 0x1F == 4 and f["cmd_set"] == 0x04 and f["cmd_id"] == 0x05 and len(f["payload"]) >= 6:
        p, r, y = struct.unpack("<hhh", f["payload"][:6]); pos.update(pitch=p / 10, roll=r / 10, yaw=y / 10)

latest = {"img": None, "t_rx": 0.0, "t_dec": 0.0, "n": 0}
def decoder():
    ctx = av.CodecContext.create("h264", "r")
    ctx.flags |= av.codec.context.Flags.low_delay
    ctx.thread_type = "NONE"           # フレームスレッドは 1 フレーム以上遅れるので使わない
    while not link.stopped.is_set():
        if not got.wait(0.2): continue
        got.clear()
        while chunks:
            t_rx, data = chunks.popleft()
            try:
                for pkt in ctx.parse(data):
                    for fr in ctx.decode(pkt):
                        latest.update(img=fr.to_ndarray(format="bgr24"), t_rx=t_rx, t_dec=time.perf_counter(), n=latest["n"] + 1)
            except av.error.InvalidDataError:
                pass   # 先頭の SPS 待ちなど

link = OsmoLink(on_video=on_video, on_duml=on_duml, mode="hb", log=lambda *a: None)
print("Pocket に接続中…")
link.start()
if not link.ready.is_set(): sys.exit("Pocket に繋がりません (PC が Pocket の Wi-Fi に接続されているか確認)")
threading.Thread(target=decoder, daemon=True).start()

# ---------- ジンバル ----------
vel = {"yaw": 0.0, "pitch": 0.0, "roll": 0.0}; vel_until = 0.0
home = None
def gimbal_loop():
    while not link.stopped.is_set():
        if time.time() < vel_until: link.gimbal_speed(yaw=vel["yaw"], roll=vel["roll"], pitch=vel["pitch"])
        time.sleep(0.05)
threading.Thread(target=gimbal_loop, daemon=True).start()

def wrap(a): return (a + 180) % 360 - 180
def recenter():
    if not home or "yaw" not in pos: return
    t = time.time()
    while time.time() - t < 4:
        e = {k: wrap(home[k] - pos[k]) for k in ("yaw", "pitch", "roll")}
        if all(abs(v) < 0.7 for v in e.values()): break
        sp = {k: max(-60, min(60, 2.5 * v)) for k, v in e.items()}
        link.gimbal_speed(yaw=sp["yaw"], roll=sp["roll"], pitch=-sp["pitch"]); time.sleep(0.05)
    link.gimbal_speed(0, 0, 0)

# ---------- 表示 ----------
WIN = "Osmo Pocket live"
cv2.namedWindow(WIN, cv2.WINDOW_NORMAL); cv2.resizeWindow(WIN, 1280, 720)
fps_t, fps_n, fps = time.time(), 0, 0.0
last_n = -1
while True:
    img = latest["img"]
    if img is not None and latest["n"] != last_n:
        last_n = latest["n"]; fps_n += 1
        view = img.copy()
        if time.time() - fps_t >= 1: fps, fps_n, fps_t = fps_n / (time.time() - fps_t), 0, time.time()
        g = f"yaw {pos.get('yaw', 0):6.1f}  pitch {pos.get('pitch', 0):6.1f}  roll {pos.get('roll', 0):5.1f}" if pos else "gimbal: --"
        info = f"{fps:4.1f} fps  rx->decoded {1000 * (latest['t_dec'] - latest['t_rx']):4.1f} ms  {link.stats['video_bytes'] * 8 / 1e6:6.1f} Mbit total   {g}"
        cv2.putText(view, info, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
        cv2.putText(view, info, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        if clock_mode:
            ms = int(time.time() * 1000) % 100000
            txt = f"{ms // 1000:02d}.{ms % 1000:03d}"
            cv2.rectangle(view, (view.shape[1] - 430, view.shape[0] - 130), (view.shape[1], view.shape[0]), (0, 0, 0), -1)
            cv2.putText(view, txt, (view.shape[1] - 420, view.shape[0] - 30), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 255, 0), 6)
        cv2.imshow(WIN, view)
    elif img is None:
        blank = np.zeros((720, 1280, 3), np.uint8)
        cv2.putText(blank, f"waiting for video...  {dict(link.stats)}", (20, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        cv2.imshow(WIN, blank)
    if home is None and "yaw" in pos: home = dict(pos)
    if auto_exit and time.time() - t_start > auto_exit:
        if img is not None: cv2.imwrite("capture/live_view_snap.png", view)
        print(f"fps {fps:.1f}, decoded frames {latest['n']}, rx->decoded {1000 * (latest['t_dec'] - latest['t_rx']):.1f} ms"); break
    k = cv2.waitKey(1) & 0xFF
    if k in (27, ord("x"), ord("X")) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1: break
    sp = 90 if chr(k).isupper() else 30
    m = {"w": ("pitch", -1), "s": ("pitch", 1), "a": ("yaw", -1), "d": ("yaw", 1), "q": ("roll", -1), "e": ("roll", 1)}
    if k != 255 and chr(k).lower() in m:
        axis, sgn = m[chr(k).lower()]
        vel = {"yaw": 0.0, "pitch": 0.0, "roll": 0.0}; vel[axis] = sgn * sp; vel_until = time.time() + 0.15
    elif k == ord(" "):
        vel_until = 0; link.gimbal_speed(0, 0, 0)
    elif k in (ord("c"), ord("C")):
        threading.Thread(target=recenter, daemon=True).start()

link.stop(); cv2.destroyAllWindows()
if record: record.close()
print("stats:", dict(link.stats))
