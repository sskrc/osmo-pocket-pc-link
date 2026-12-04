"""Mimo のアプリ心拍 (DUML 0x00/0x00 → カメラ 0x01, payload [datalink_type=1(WiFi), state]) を送って
type 2 (映像) が来るか確かめる。
  py -3.14 video_test.py [秒数] [state]
"""
import sys, time, threading, collections, pathlib
from osmo_link import OsmoLink

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 8
state = int(sys.argv[2]) if len(sys.argv) > 2 else 0
out = pathlib.Path(__file__).with_name("capture") / "live_hb.raw"
fp = open(out, "wb"); seen = collections.Counter(); samples = {}

def on_duml(f):
    k = (f["sender"], f["receiver"], f["cmd_type"], f["cmd_set"], f["cmd_id"]); seen[k] += 1
    samples.setdefault(k, f["payload"][:24].hex())

link = OsmoLink(on_video=lambda b, g, s: fp.write(b), on_duml=on_duml, mode="none", log=print)
link.start()
pl = bytes((1, ((state & 1) << 5) | (state << 6) & 0xFF))
def hb():
    while not link.stopped.is_set():
        link.send_duml(0x01, 0x00, 0x00, pl); time.sleep(1.0)
threading.Thread(target=hb, daemon=True).start()
t0 = time.time()
while time.time() - t0 < secs:
    time.sleep(1); print(f"{time.time()-t0:4.1f}s", dict(link.stats))
link.stop(); time.sleep(0.3); fp.close()
print("raw bytes:", out.stat().st_size)
for k, n in seen.most_common(25):
    print("  %02x->%02x t=%02x %02x/%02x x%d  %s" % (*k, n, samples[k]))
