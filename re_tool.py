"""arm64 .so の簡易解析: シンボル検索・呼び出し元検索・逆アセンブル・文字列参照検索。
  py -3.14 re_tool.py LIB sym  REGEX            シンボル一覧
  py -3.14 re_tool.py LIB callers SYMREGEX      そのシンボルを BL で呼ぶ場所と直前の命令
  py -3.14 re_tool.py LIB dis ADDR [N]          逆アセンブル
  py -3.14 re_tool.py LIB strref TEXT           文字列を ADRP+ADD で参照する場所
"""
import sys, re, struct, functools, pickle, pathlib
from elftools.elf.elffile import ELFFile
import capstone

LIB = sys.argv[1]
f = open(LIB, "rb"); data = f.read(); elf = ELFFile(open(LIB, "rb"))
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); md.detail = False

def segs():
    return [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
SEGS = segs()
def v2o(v):
    for va, off, sz in SEGS:
        if va <= v < va + sz: return off + v - va
def o2v(o):
    for va, off, sz in SEGS:
        if off <= o < off + sz: return va + o - off

@functools.lru_cache
def symbols():
    out = {}
    for name in (".dynsym", ".symtab"):
        s = elf.get_section_by_name(name)
        if s:
            for sym in s.iter_symbols():
                if sym["st_value"] and sym.name: out[sym.name] = sym["st_value"]
    return out

def text():
    s = elf.get_section_by_name(".text"); return s["sh_addr"], s["sh_offset"], s["sh_size"]

def bl_index():
    cache = pathlib.Path(LIB + ".bl.pkl")
    if cache.exists(): return pickle.loads(cache.read_bytes())
    va, off, sz = text(); idx = {}
    for i in range(0, sz - 3, 4):
        w = struct.unpack_from("<I", data, off + i)[0]
        if (w & 0xFC000000) in (0x94000000, 0x14000000):   # BL / B
            imm = w & 0x3FFFFFF
            if imm & 0x2000000: imm -= 0x4000000
            idx.setdefault(va + i + imm * 4, []).append(va + i)
    cache.write_bytes(pickle.dumps(idx)); return idx

def dis(addr, n=30):
    o = v2o(addr)
    for ins in md.disasm(data[o:o + n * 4], addr):
        print(f"  {ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")

def plt_targets(symaddr):
    """PLT 経由の呼び出しも拾うため、シンボルのアドレスに加え PLT スタブも探す（関数がローカル定義ならそのまま）。"""
    return [symaddr]

cmd = sys.argv[2]
if cmd == "sym":
    rx = re.compile(sys.argv[3])
    for n, a in sorted(symbols().items(), key=lambda x: x[1]):
        if rx.search(n): print(hex(a), n)
elif cmd == "callers":
    rx = re.compile(sys.argv[3]); idx = bl_index()
    for n, a in symbols().items():
        if not rx.search(n): continue
        a &= ~1
        for c in idx.get(a, []):
            print(f"== call {n[:90]} from {c:#x}"); dis(c - 4 * 14, 16)
elif cmd == "dis":
    dis(int(sys.argv[3], 16), int(sys.argv[4]) if len(sys.argv) > 4 else 30)
elif cmd in ("strref", "addrref"):
    if cmd == "strref":
        t = sys.argv[3].encode(); so = data.find(t)
        if so < 0: sys.exit("not found")
        sv = o2v(so); print("string at", hex(sv))
    else:
        sv = int(sys.argv[3], 16)
    va, off, sz = text(); page = sv & ~0xFFF
    for i in range(0, sz - 7, 4):
        w = struct.unpack_from("<I", data, off + i)[0]
        if (w & 0x9F000000) == 0x90000000:   # ADRP
            pc = va + i
            immlo = (w >> 29) & 3; immhi = (w >> 5) & 0x7FFFF
            imm = ((immhi << 2) | immlo)
            if imm & (1 << 20): imm -= 1 << 21
            if (pc & ~0xFFF) + (imm << 12) == page:
                w2 = struct.unpack_from("<I", data, off + i + 4)[0]
                if (w2 & 0xFF800000) == 0x91000000 and ((w2 >> 10) & 0xFFF) == (sv & 0xFFF):
                    print("ref at", hex(pc))
