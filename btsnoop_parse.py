"""bugreport.zip（または btsnoop_hci.log）から BLE の ATT 書き込み/通知を取り出し、DUML として解読する。
  py -3.14 btsnoop_parse.py capture/bugreport_mimo.zip [出力txt]
"""
import sys, struct, zipfile, io, collections, datetime, pathlib
import duml

def load(path):
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if "btsnoop" in n.lower()]
        print("btsnoop files in zip:", names)
        if not names: sys.exit("btsnoop not found in bugreport")
        # 一番大きいもの（=フルログ）
        names.sort(key=lambda n: z.getinfo(n).file_size, reverse=True)
        return z.read(names[0])
    return open(path, "rb").read()

def records(data):
    assert data[:8] == b"btsnoop\0", data[:16]
    dlt = struct.unpack(">I", data[12:16])[0]
    off = 16
    while off + 24 <= len(data):
        olen, ilen, flags, drops, ts = struct.unpack(">IIIIq", data[off:off + 24])
        pkt = data[off + 24: off + 24 + ilen]; off += 24 + ilen
        yield dlt, flags, ts, pkt

def att_events(data):
    """(time, dir, handle, opcode, value) を返す。dir: 'tx'=スマホ->Pocket, 'rx'=Pocket->スマホ"""
    frag = {}
    for dlt, flags, ts, pkt in records(data):
        if dlt == 1002:  # H4: 先頭が HCI パケット種別
            if not pkt or pkt[0] != 0x02: continue
            pkt = pkt[1:]
        elif dlt != 1001: continue
        if len(pkt) < 4: continue
        hdr, alen = struct.unpack("<HH", pkt[:4])
        conn, pb = hdr & 0x0FFF, (hdr >> 12) & 0x3
        d = "rx" if flags & 1 else "tx"
        body = pkt[4:4 + alen]
        key = (conn, d)
        if pb in (0, 2):
            frag[key] = bytearray(body)
        elif key in frag:
            frag[key] += body
        else: continue
        b = frag[key]
        if len(b) < 4: continue
        llen, cid = struct.unpack("<HH", b[:4])
        if len(b) - 4 < llen: continue
        del frag[key]
        if cid != 0x0004: continue  # ATT のみ
        att = bytes(b[4:4 + llen])
        op = att[0]
        if op in (0x12, 0x52, 0x1B, 0x1D) and len(att) >= 3:
            h = struct.unpack("<H", att[1:3])[0]
            yield ts, d, conn, h, op, att[3:]
        elif op in (0x0A, 0x0B, 0x08, 0x09, 0x10, 0x11, 0x01):
            yield ts, d, conn, None, op, att[1:]

def main():
    src = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else str(pathlib.Path(src).with_suffix(".att.txt"))
    data = load(src)
    lines = []; streams = collections.defaultdict(bytes); per = collections.Counter()
    for ts, d, conn, h, op, val in att_events(data):
        t = datetime.datetime(1, 1, 1) + datetime.timedelta(microseconds=ts) if ts > 0 else None
        tstr = t.strftime("%H:%M:%S.%f")[:-3] if t else str(ts)
        lines.append(f"{tstr} {d} conn={conn:#x} h={h if h is None else hex(h)} op={op:#04x} {val.hex()}")
        if h is None: continue
        per[(d, h)] += 1
        k = (d, conn, h)
        streams[k] += val
        frames, rest = duml.parse_stream(streams[k]); streams[k] = rest
        for f in frames:
            lines.append(f"      DUML ok={f['ok']} {f['sender']:#04x}->{f['receiver']:#04x} seq={f['seq']} "
                         f"type={f['cmd_type']:#04x} set={f['cmd_set']:#04x} id={f['cmd_id']:#04x} pl={f['payload'].hex()}")
    pathlib.Path(out).write_text("\n".join(lines), encoding="utf-8")
    print("ATT counts by (dir, handle):", dict(per))
    print("lines:", len(lines), "->", out)

if __name__ == "__main__":
    main()
