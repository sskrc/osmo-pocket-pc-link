"""ADB でスマホ画面を操作する小道具。
  py -3.14 phone.py ui            画面上の文字と座標を一覧
  py -3.14 phone.py tap X Y
  py -3.14 phone.py find 文字列    その文字を含む要素をタップ
  py -3.14 phone.py shot NAME     スクリーンショットを scratch に保存
"""
import subprocess, sys, re, xml.etree.ElementTree as ET, os, pathlib

ADB = os.environ.get("ADB", "adb")   # adb のパス (PATH に無ければ環境変数 ADB で指定)
SCRATCH = pathlib.Path(os.environ.get("OSMO_SCRATCH", pathlib.Path(__file__).with_name("shots")))

def adb(*a, binary=False):
    r = subprocess.run([ADB, *a], capture_output=True)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

def ui():
    adb("shell", "uiautomator", "dump", "/data/local/tmp/ui.xml")
    xml = adb("exec-out", "cat", "/data/local/tmp/ui.xml", binary=True).decode("utf-8", "replace")
    xml = xml[xml.find("<?xml"):]
    out = []
    for n in ET.fromstring(xml).iter("node"):
        t = n.get("text") or n.get("content-desc") or ""
        if not t: continue
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
        out.append((t, (x1 + x2) // 2, (y1 + y2) // 2, n.get("checked"), n.get("resource-id")))
    return out

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "ui":
        for t, x, y, c, rid in ui(): print(f"{x:5} {y:5} chk={c:5} {t!r} {rid}")
    elif cmd == "tap":
        adb("shell", "input", "tap", sys.argv[2], sys.argv[3])
    elif cmd == "find":
        hits = [e for e in ui() if sys.argv[2] in e[0]]
        if not hits: print("not found"); sys.exit(1)
        t, x, y, *_ = hits[0]; adb("shell", "input", "tap", str(x), str(y)); print("tapped", t, x, y)
    elif cmd == "shot":
        SCRATCH.mkdir(parents=True, exist_ok=True)
        p = SCRATCH / f"{sys.argv[2]}.png"; p.write_bytes(adb("exec-out", "screencap", "-p", binary=True)); print(p)
