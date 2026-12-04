"""関数 ADDR から N 命令の範囲の BL 先をシンボル名付きで表示: py -3.14 bl_targets.py LIB ADDR N"""
import sys, re
from elftools.elf.elffile import ELFFile
import capstone
LIB, A, N = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3])
data = open(LIB, "rb").read(); elf = ELFFile(open(LIB, "rb"))
SEGS = [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
def v2o(v):
    for va, off, sz in SEGS:
        if va <= v < va + sz: return off + v - va
sym = {}
for nm in (".dynsym", ".symtab"):
    s = elf.get_section_by_name(nm)
    if s:
        for x in s.iter_symbols():
            if x["st_value"] and x.name: sym[x["st_value"] & ~1] = x.name
# PLT: map stub addresses to names via .rela.plt
plt = elf.get_section_by_name(".plt"); rel = elf.get_section_by_name(".rela.plt")
dsym = elf.get_section_by_name(".dynsym")
got2name = {r["r_offset"]: dsym.get_symbol(r["r_info_sym"]).name for r in rel.iter_relocations()}
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
po = plt["sh_offset"]; pa = plt["sh_addr"]
ins = list(md.disasm(data[po:po + plt["sh_size"]], pa))
for i in range(len(ins) - 2):
    if ins[i].mnemonic == "adrp" and ins[i + 1].mnemonic == "ldr":
        page = int(ins[i].op_str.split("#")[1], 16)
        m = re.search(r"#(0x[0-9a-f]+)\]", ins[i + 1].op_str)
        if m and page + int(m.group(1), 16) in got2name: sym.setdefault(ins[i].address, got2name[page + int(m.group(1), 16)])
o = v2o(A)
for i in md.disasm(data[o:o + N * 4], A):
    if i.mnemonic in ("bl", "b") and i.op_str.startswith("#"):
        t = int(i.op_str[1:], 16)
        if t in sym: print(f"{i.address:#x} {i.mnemonic} {sym[t][:140]}")
