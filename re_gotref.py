"""GOT 経由でシンボルを参照するコードを探す: py -3.14 re_gotref.py LIB SYMREGEX [前後の命令数]"""
import sys, struct, re as _re
lib, rx = sys.argv[1], _re.compile(sys.argv[2]); ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 12
sys.argv = [sys.argv[0], lib, "sym", "^$"]
exec(open("re_tool.py", encoding="utf-8").read().split("cmd = sys.argv[2]")[0])
slots = {}
for sec in elf.iter_sections():
    if sec.name.startswith(".rela"):
        st = elf.get_section(sec["sh_link"])
        for r in sec.iter_relocations():
            if r["r_info_sym"] and rx.search(st.get_symbol(r["r_info_sym"]).name or ""):
                slots[r["r_offset"]] = st.get_symbol(r["r_info_sym"]).name
print({hex(k): v[:80] for k, v in slots.items()})
va, off, sz = text()
for i in range(0, sz - 7, 4):
    w = struct.unpack_from("<I", data, off + i)[0]
    if (w & 0x9F000000) != 0x90000000: continue
    rd = w & 31; immlo = (w >> 29) & 3; immhi = (w >> 5) & 0x7FFFF; imm = (immhi << 2) | immlo
    if imm & (1 << 20): imm -= 1 << 21
    page = ((va + i) & ~0xFFF) + (imm << 12)
    for k in range(1, 4):
        w2 = struct.unpack_from("<I", data, off + i + 4 * k)[0]
        if (w2 & 0xFFC00000) == 0xF9400000 and ((w2 >> 5) & 31) == rd:
            tgt = page + ((w2 >> 10) & 0xFFF) * 8
            if tgt in slots:
                pc = va + i; print(f"== {pc:#x} -> {slots[tgt][:70]}"); dis(pc - 4 * 4, ctx)
            break
