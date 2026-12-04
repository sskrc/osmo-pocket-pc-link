"""ジンバルのデモ: 指定角度へ動かして元に戻す (osmo_link の速度指令 + 角度フィードバック)。
  py -3.14 gimbal_demo.py
"""
import time, struct
from osmo_link import OsmoLink

pos = {}
def on_duml(f):
    if f["sender"] & 0x1F == 4 and f["cmd_set"] == 0x04 and f["cmd_id"] == 0x05 and len(f["payload"]) >= 6:
        p, r, y = struct.unpack("<hhh", f["payload"][:6]); pos.update(pitch=p / 10, roll=r / 10, yaw=y / 10)

def wrap(a): return (a + 180) % 360 - 180

def goto(link, yaw=None, pitch=None, roll=None, timeout=6.0):
    """角度 (度) へ比例制御で移動。None の軸は今の値を保つ。"""
    tgt = dict(yaw=pos["yaw"] if yaw is None else yaw, pitch=pos["pitch"] if pitch is None else pitch,
               roll=pos["roll"] if roll is None else roll)
    t = time.time()
    while time.time() - t < timeout:
        e = {k: wrap(tgt[k] - pos[k]) for k in tgt}
        if all(abs(v) < 0.7 for v in e.values()): break
        sp = {k: max(-60, min(60, 2.5 * v)) for k, v in e.items()}
        # pitch は正の速度で下向き = 角度が減る
        link.gimbal_speed(yaw=sp["yaw"], roll=sp["roll"], pitch=-sp["pitch"])
        time.sleep(0.05)
    link.gimbal_speed(0, 0, 0)
    time.sleep(0.3)
    print(f"  -> yaw {pos['yaw']:7.1f}  pitch {pos['pitch']:6.1f}  roll {pos['roll']:5.1f}")

if __name__ == "__main__":
    link = OsmoLink(on_duml=on_duml, mode="none", log=lambda *a: None); link.start()
    t = time.time()
    while "yaw" not in pos and time.time() - t < 5: time.sleep(0.05)
    if "yaw" not in pos: raise SystemExit("ジンバルの角度が届きません")
    home = dict(pos); print("start", home)
    print("yaw +30"); goto(link, yaw=wrap(home["yaw"] + 30))
    print("yaw -30"); goto(link, yaw=wrap(home["yaw"] - 30))
    print("pitch -20 (下)"); goto(link, yaw=home["yaw"], pitch=home["pitch"] - 20)
    print("戻す"); goto(link, yaw=home["yaw"], pitch=home["pitch"], roll=0)
    link.stop()
