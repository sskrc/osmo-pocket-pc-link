"""TcpServicePort::SetServerInfo の呼び出し箇所ごとに port(w2) と type(w3) の定数を一覧する。"""
import re, pickle
from elftools.elf.elffile import ELFFile
import capstone

LIB = "capture/apk/libdjisdk_jni.so"
data = open(LIB, "rb").read(); elf = ELFFile(open(LIB, "rb"))
SEGS = [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
def v2o(v):
    for va, off, sz in SEGS:
        if va <= v < va + sz: return off + v - va
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
idx = pickle.load(open(LIB + ".bl.pkl", "rb"))
for stub in (0x298eaa0, 0x298eab0):
    for c in idx.get(stub, []):
        o = v2o(c - 4 * 40); ins = list(md.disasm(data[o:o + 41 * 4], c - 4 * 40))
        regs = {}
        for i in ins:
            m = re.match(r"(w2|w3), (.+)$", i.op_str)
            if m and i.mnemonic in ("mov", "orr", "movz"): regs[m.group(1)] = m.group(2)
            if i.mnemonic == "bl" and i.address != c: regs = {}
        print(f"stub {stub:#x} call {c:#x} port={regs.get('w2')} type={regs.get('w3')}")
