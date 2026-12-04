"""0x04/0x0C (Ext Ctrl Accel = 速度制御) と 0x04/0x0A (角度) を小さい値で試し、角度変化を見る。"""
import time, struct
from osmo_link import OsmoLink

pos = {}
def on_duml(f):
    if f["sender"] & 0x1F == 4 and f["cmd_set"] == 0x04:
        if f["cmd_id"] == 0x05 and len(f["payload"]) >= 6:
            p, r, y = struct.unpack("<hhh", f["payload"][:6]); pos.update(pitch=p / 10, roll=r / 10, yaw=y / 10)
        elif f["cmd_id"] in (0x0C, 0x0A, 0x14) or f["cmd_type"] & 0x80:
            print("   reply", hex(f["cmd_id"]), f["payload"].hex())

link = OsmoLink(on_duml=on_duml); link.start()
t = time.time()
while "pitch" not in pos and time.time() - t < 5: time.sleep(0.05)

def run(cmd, payload, secs=1.0, label=""):
    b = dict(pos); t = time.time()
    while time.time() - t < secs:
        link.send_duml(0x04, 0x04, cmd, payload, cmd_type=0x40); time.sleep(0.05)
    time.sleep(0.6)
    print(f"{label:28} pitch {b['pitch']:6.1f}->{pos['pitch']:6.1f}  roll {b['roll']:5.1f}->{pos['roll']:5.1f}  yaw {b['yaw']:6.1f}->{pos['yaw']:6.1f}")

for flags in (0x80, 0x00, 0x01):
    for i, name in enumerate(("a0", "a1", "a2")):
        v = [0, 0, 0]; v[i] = 150
        run(0x0C, struct.pack("<hhhB", *v, flags), label=f"0x0C {name}+15 flags={flags:#x}")
link.stop()
