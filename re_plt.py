"""PLT 経由の呼び出し元を探す: py -3.14 re_plt.py LIB SYMBOL [前の命令数]"""
import sys, struct
sys.argv = [sys.argv[0], sys.argv[1], "sym", "^$"] + sys.argv[2:]
exec(open("re_tool.py", encoding="utf-8").read().split("cmd = sys.argv[2]")[0])
name = sys.argv[4]; back = int(sys.argv[5]) if len(sys.argv) > 5 else 10
got = None
for sec in elf.iter_sections():
    if sec.name == ".rela.plt":
        st = elf.get_section(sec["sh_link"])
        for r in sec.iter_relocations():
            if st.get_symbol(r["r_info_sym"]).name == name: got = r["r_offset"]
print("GOT", hex(got))
plt = elf.get_section_by_name(".plt"); pva, poff, psz = plt["sh_addr"], plt["sh_offset"], plt["sh_size"]
stub = None
for i in range(0, psz - 8, 4):
    w = struct.unpack_from("<I", data, poff + i)[0]
    if (w & 0x9F00001F) == 0x90000010:  # adrp x16
        immlo = (w >> 29) & 3; immhi = (w >> 5) & 0x7FFFF; imm = (immhi << 2) | immlo
        if imm & (1 << 20): imm -= 1 << 21
        page = ((pva + i) & ~0xFFF) + (imm << 12)
        w2 = struct.unpack_from("<I", data, poff + i + 4)[0]
        if (w2 & 0xFFC003FF) == 0xF9400211 and page + ((w2 >> 10) & 0xFFF) * 8 == got:
            stub = pva + i
print("stub", hex(stub) if stub else None)
for c in bl_index().get(stub, []):
    print("==", hex(c)); dis(c - back * 4, back + 1)
