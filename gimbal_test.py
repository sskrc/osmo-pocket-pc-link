"""ジンバル操作テスト: 0x04/0x01 (Gimbal Control, 3値 363..1685, 中央1024) を1軸ずつ1秒送り、角度の変化を見る。"""
import time, struct, threading
from osmo_link import OsmoLink

pos = {}
def on_duml(f):
    if f["sender"] & 0x1F == 4 and f["cmd_set"] == 0x04 and f["cmd_id"] == 0x05 and len(f["payload"]) >= 6:
        p, r, y = struct.unpack("<hhh", f["payload"][:6]); pos.update(pitch=p / 10, roll=r / 10, yaw=y / 10, t=time.time())

link = OsmoLink(on_duml=on_duml); link.start()
t = time.time()
while "t" not in pos and time.time() - t < 5: time.sleep(0.05)
print("start", pos)

def push(vals, secs=1.0, label=""):
    before = dict(pos)
    t = time.time()
    while time.time() - t < secs:
        link.send_duml(0x04, 0x04, 0x01, struct.pack("<HHH", *vals), cmd_type=0x00); time.sleep(0.05)
    time.sleep(0.6)
    print(f"{label:12} {vals}  pitch {before['pitch']:6.1f}->{pos['pitch']:6.1f}  roll {before['roll']:6.1f}->{pos['roll']:6.1f}  yaw {before['yaw']:6.1f}->{pos['yaw']:6.1f}")

for i in range(3):
    v = [1024, 1024, 1024]; v[i] = 1024 + 250; push(v, label=f"axis{i} +")
    v = [1024, 1024, 1024]; v[i] = 1024 - 250; push(v, label=f"axis{i} -")
print("stats", dict(link.stats))
link.stop()
