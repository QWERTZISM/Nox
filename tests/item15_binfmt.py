#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 15 matrix remainder rows suite (split for the
1,200-line structure cap; shared harness/oracle state in
tests/item15_rows_common.py)."""
import math
import random
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from item15_rows_common import *  # noqa: F401,F403
import item15_rows_common as common
check = common.check
diff_cases = common.diff_cases

BINFMT_HEADER = """
import "std/binfmt_pe.nx";
function p_ll(r:Result<long long,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print(r.unwrap());}
}
function p_ull(r:Result<unsigned long long,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print(r.unwrap());}
}
function p_str(r:Result<String,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {
        let s=r.take();
        print(s.length());
        if s.length()==0 {print("-");}
        else {print(s.to_string());}
    }
}
"""
# BinfmtReader is move-only, so dump code is inlined in the
# generated program body rather than passed to a helper
# function (method receivers borrow; free-function class
# parameters consume).


def _elf_header_code():
    return """
    let hr=reader.elf_header();
    if hr.is_err() {print("err");print(hr.unwrap_err());}
    else {
        let hd=hr.unwrap();
        print(hd.elf_type);print(hd.machine);print(hd.version);
        print(hd.entry);print(hd.phoff);print(hd.shoff);
        print(hd.flags);print(hd.ehsize);print(hd.phentsize);
        print(hd.phnum);print(hd.shentsize);print(hd.shnum);
        print(hd.shstrndx);print(hd.little_endian);
        print(hd.osabi);
        for i in range(0,hd.phnum) {
            let pr=reader.elf_program_header(i);
            if pr.is_err() {print("err");print(pr.unwrap_err());}
            else {
                let ph=pr.unwrap();
                print(ph.p_type);print(ph.flags);
                print(ph.offset);print(ph.vaddr);
                print(ph.paddr);print(ph.filesz);
                print(ph.memsz);print(ph.align);
            }
        }
        for i in range(0,hd.shnum) {
            p_str(reader.elf_section_name(i));
            let sr=reader.elf_section_header(i);
            if sr.is_err() {print("err");print(sr.unwrap_err());}
            else {
                let sh=sr.unwrap();
                print(sh.name_offset);print(sh.sh_type);
                print(sh.flags);print(sh.addr);print(sh.offset);
                print(sh.size);print(sh.link);print(sh.info);
                print(sh.addralign);print(sh.entsize);
            }
        }
    }
"""


def _symbols_code(which):
    count_fn = "elf_symtab_count" if which else "elf_dynsym_count"
    sym_fn = "elf_symtab" if which else "elf_dynsym"
    name_fn = "elf_symtab_name" if which else "elf_dynsym_name"
    return f"""
    p_ll(reader.{count_fn}());
    let indices{which}:long long[6]=[0,1,2,5,10,-1];
    for slot in range(0,6) {{
        let index=indices{which}[slot];
        if index<0 {{
            let count_r=reader.{count_fn}();
            if count_r.is_ok() {{index=count_r.unwrap()-1;}}
            else {{index=0;}}
        }}
        let sr=reader.{sym_fn}(index);
        if sr.is_err() {{print("err");print(sr.unwrap_err());}}
        else {{
            let sym=sr.unwrap();
            print(sym.name_offset);print(sym.info);
            print(sym.other);print(sym.shndx);
            print(sym.value);print(sym.size);
        }}
        p_str(reader.{name_fn}(index));
    }}
"""



def elf_oracle(data):
    assert data[:4] == b"\x7fELF" and data[4] == 2
    little = data[5] == 1
    en = "<" if little else ">"
    (elf_type, machine, version, entry, phoff, shoff, flags,
     ehsize, phentsize, phnum, shentsize, shnum,
     shstrndx) = struct.unpack_from(en + "HHIQQQIHHHHHH",
                                    data, 16)
    def section(i):
        vals = struct.unpack_from(en + "IIQQQQIIQQ", data,
                                  shoff + i * 64)
        keys = ("name_offset", "sh_type", "flags", "addr",
                "offset", "size", "link", "info", "addralign",
                "entsize")
        return dict(zip(keys, vals))
    if (shnum == 0 and shoff) or shstrndx == 0xFFFF \
            or phnum == 0xFFFF:
        sec0 = section(0)
        if shnum == 0:
            shnum = sec0["size"]
        if shstrndx == 0xFFFF:
            shstrndx = sec0["link"]
        if phnum == 0xFFFF:
            phnum = sec0["info"]
    header = dict(elf_type=elf_type, machine=machine,
                  version=version, entry=entry, phoff=phoff,
                  shoff=shoff, flags=flags, ehsize=ehsize,
                  phentsize=phentsize, phnum=phnum,
                  shentsize=shentsize, shnum=shnum,
                  shstrndx=shstrndx,
                  little_endian=1 if little else 0,
                  osabi=data[7])
    phdrs = []
    for i in range(phnum):
        vals = struct.unpack_from(en + "IIQQQQQQ", data,
                                  phoff + i * 56)
        phdrs.append(vals)
    sections = [section(i) for i in range(shnum)]

    def cstr(table_off, table_size, name_off):
        start = table_off + name_off
        end = data.index(b"\x00", start, table_off + table_size)
        return data[start:end].decode()

    names = []
    for sh in sections:
        if shstrndx == 0:
            names.append(None)
        else:
            tab = sections[shstrndx]
            names.append(cstr(tab["offset"], tab["size"],
                              sh["name_offset"]))

    def symbols(sh_type):
        for sh in sections:
            if sh["sh_type"] == sh_type:
                tab = sections[sh["link"]]
                out = []
                for i in range(sh["size"] // 24):
                    vals = struct.unpack_from(
                        en + "IBBHQQ", data,
                        sh["offset"] + i * 24)
                    name = cstr(tab["offset"], tab["size"],
                                vals[0])
                    out.append((vals, name))
                return out
        return None

    return dict(header=header, phdrs=phdrs, sections=sections,
                names=names, dynsym=symbols(11),
                symtab=symbols(2))


def elf_expected(data):
    oracle = elf_oracle(data)
    hd = oracle["header"]
    lines = ["1", str(len(data))]
    for key in ("elf_type", "machine", "version", "entry",
                "phoff", "shoff", "flags", "ehsize",
                "phentsize", "phnum", "shentsize", "shnum",
                "shstrndx", "little_endian", "osabi"):
        lines.append(str(hd[key]))
    for ph in oracle["phdrs"]:
        lines += [str(v) for v in ph]
    for sh, name in zip(oracle["sections"], oracle["names"]):
        if name is None:
            lines += ["err", "5"]
        else:
            lines += [str(len(name)), name or "-"]
        for key in ("name_offset", "sh_type", "flags", "addr",
                    "offset", "size", "link", "info",
                    "addralign", "entsize"):
            lines.append(str(sh[key]))
    for syms in (oracle["dynsym"], oracle["symtab"]):
        if syms is None:
            lines += ["err", "5"]
            count = 0
        else:
            lines.append(str(len(syms)))
            count = len(syms)
        for index in (0, 1, 2, 5, 10, count - 1 if count else 0):
            if syms is None or index < 0 or index >= count:
                lines += ["err", "5", "err", "5"]
            else:
                vals, name = syms[index]
                lines += [str(v) for v in vals]
                lines += [str(len(name)), name or "-"]
    # section_by_name probes
    for probe in (".text", ".no_such_section_xyz"):
        if probe in oracle["names"]:
            lines.append(str(oracle["names"].index(probe)))
        else:
            lines += ["err", "5"]
    return lines, oracle


ELF_DUMP = BINFMT_HEADER + """
let loaded=binfmt_pe_read_file(arg(1),268435456);
if loaded.is_err() {print("err");print(loaded.unwrap_err());}
else {
    let reader=loaded.take();
    print(reader.kind());
    print(reader.length());
""" + _elf_header_code() + _symbols_code(0) + _symbols_code(1) + """
    p_ll(reader.elf_section_by_name(".text"));
    p_ll(reader.elf_section_by_name(".no_such_section_xyz"));
}
"""


def make_elf_be(extended):
    shstr = b"\x00.text\x00.shstrtab\x00"
    text_off, shstr_off, shoff = 120, 136, 160
    total = shoff + 3 * 64
    data = bytearray(total)
    data[0:4] = b"\x7fELF"
    data[4] = 2
    data[5] = 2  # big-endian
    data[6] = 1
    phnum = 0xFFFF if extended else 1
    shnum = 0 if extended else 3
    shstrndx = 0xFFFF if extended else 2
    struct.pack_into(">HHIQQQIHHHHHH", data, 16, 2, 62, 1,
                     0x1000, 64, shoff, 0, 64, 56, phnum, 64,
                     shnum, shstrndx)
    struct.pack_into(">IIQQQQQQ", data, 64, 1, 5, 0, 0, 0,
                     total, total, 0x1000)
    data[text_off:text_off + 16] = bytes(range(16))
    data[shstr_off:shstr_off + len(shstr)] = shstr
    # Section 0 carries the extended-numbering escapes.
    struct.pack_into(">IIQQQQIIQQ", data, shoff, 0, 0, 0, 0, 0,
                     3 if extended else 0,
                     2 if extended else 0,
                     1 if extended else 0, 0, 0)
    struct.pack_into(">IIQQQQIIQQ", data, shoff + 64, 1, 1, 6,
                     0x1000, text_off, 16, 0, 0, 16, 0)
    struct.pack_into(">IIQQQQIIQQ", data, shoff + 128, 7, 3, 0,
                     0, shstr_off, len(shstr), 0, 0, 1, 0)
    return bytes(data)


def make_elf_symtab():
    shstr = b"\x00.text\x00.symtab\x00.strtab\x00.shstrtab\x00"
    strtab = b"\x00my_func\x00my_var\x00"
    text_off = 64
    symtab_off = 80
    strtab_off = symtab_off + 3 * 24
    shstr_off = strtab_off + len(strtab)
    shoff = (shstr_off + len(shstr) + 7) & ~7
    total = shoff + 5 * 64
    data = bytearray(total)
    data[0:4] = b"\x7fELF"
    data[4] = 2
    data[5] = 1
    data[6] = 1
    struct.pack_into("<HHIQQQIHHHHHH", data, 16, 2, 62, 1,
                     0x1000, 0, shoff, 0, 64, 0, 0, 64, 5, 4)
    data[text_off:text_off + 16] = b"\x90" * 16
    struct.pack_into("<IBBHQQ", data, symtab_off, 0, 0, 0, 0,
                     0, 0)
    struct.pack_into("<IBBHQQ", data, symtab_off + 24, 1, 0x12,
                     0, 1, 0x1000, 16)
    struct.pack_into("<IBBHQQ", data, symtab_off + 48, 9, 0x11,
                     0, 1, 0x2000, 8)
    data[strtab_off:strtab_off + len(strtab)] = strtab
    data[shstr_off:shstr_off + len(shstr)] = shstr
    sections = [
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (1, 1, 6, 0x1000, text_off, 16, 0, 0, 16, 0),
        (7, 2, 0, 0, symtab_off, 72, 3, 1, 8, 24),
        (15, 3, 0, 0, strtab_off, len(strtab), 0, 0, 1, 0),
        (23, 3, 0, 0, shstr_off, len(shstr), 0, 0, 1, 0),
    ]
    for i, sh in enumerate(sections):
        struct.pack_into("<IIQQQQIIQQ", data, shoff + i * 64,
                         *sh)
    return bytes(data)


def make_pe():
    """Byte-built PE32+ with exports, imports, COFF symbols,
    and a long section name. Returns (bytes, facts)."""
    e_lfanew = 128
    coff = e_lfanew + 4
    opt = coff + 20
    opt_size = 240
    sections_off = opt + opt_size
    sym_ptr = 0xC00
    num_symbols = 4
    strtab_off = sym_ptr + num_symbols * 18
    long_section = b"long_section_name\x00"
    long_symbol = b"a_very_long_symbol_name\x00"
    strtab_size = 4 + len(long_section) + len(long_symbol)
    total = strtab_off + strtab_size
    data = bytearray(total)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 60, e_lfanew)
    data[e_lfanew:e_lfanew + 4] = b"PE\x00\x00"
    struct.pack_into("<HHIIIHH", data, coff, 0x8664, 3,
                     0x5E2A5A00, sym_ptr, num_symbols, opt_size,
                     0x2022)
    struct.pack_into("<HBB", data, opt, 0x20B, 14, 0)
    struct.pack_into("<III", data, opt + 4, 0x200, 0x400, 0)
    struct.pack_into("<II", data, opt + 16, 0x1010, 0x1000)
    struct.pack_into("<Q", data, opt + 24, 0x140000000)
    struct.pack_into("<II", data, opt + 32, 0x1000, 0x200)
    struct.pack_into("<II", data, opt + 56, 0x4000, 0x200)
    struct.pack_into("<HH", data, opt + 68, 3, 0x8160)
    struct.pack_into("<I", data, opt + 108, 16)
    # .rdata layout (RVA 0x2000, file 0x600).
    rdata_rva, rdata_off = 0x2000, 0x600

    def put_str(rva, text):
        off = rdata_off + (rva - rdata_rva)
        data[off:off + len(text) + 1] = text + b"\x00"
        return rva + len(text) + 1

    export_rva = 0x2000
    functions_rva = 0x2028
    names_rva = 0x2038
    ordinals_rva = 0x2044
    cursor = 0x2050
    dll_name_rva = cursor
    cursor = put_str(cursor, b"synthetic.dll")
    alpha_rva = cursor
    cursor = put_str(cursor, b"AlphaFunc")
    beta_rva = cursor
    cursor = put_str(cursor, b"BetaFunc")
    delta_rva = cursor
    cursor = put_str(cursor, b"DeltaFunc")
    forwarder_rva = cursor
    cursor = put_str(cursor, b"OTHERDLL.ForwardedFunc")
    struct.pack_into("<IIHHIIIII", data, rdata_off, 0,
                     0x5E2A5A00, 1, 2, dll_name_rva, 1, 4, 3,
                     functions_rva)
    # The pack above is 36 bytes; addr_names/ordinals follow.
    struct.pack_into("<II", data, rdata_off + 32, names_rva,
                     ordinals_rva)
    for i, rva in enumerate([0x1010, 0x1020, forwarder_rva,
                             0x1030]):
        struct.pack_into("<I", data,
                         rdata_off + (functions_rva - rdata_rva)
                         + i * 4, rva)
    for i, rva in enumerate([alpha_rva, beta_rva, delta_rva]):
        struct.pack_into("<I", data,
                         rdata_off + (names_rva - rdata_rva)
                         + i * 4, rva)
    for i, ordinal in enumerate([0, 1, 3]):
        struct.pack_into("<H", data,
                         rdata_off + (ordinals_rva - rdata_rva)
                         + i * 2, ordinal)
    export_size = cursor - export_rva
    # Imports at RVA 0x2100.
    import_rva = 0x2100
    thunk0_rva = 0x2140
    iat0_rva = 0x2180
    thunk1_rva = 0x21C0
    cursor = 0x2200
    kernel_rva = cursor
    cursor = put_str(cursor, b"KERNEL32.dll")
    ws2_rva = cursor
    cursor = put_str(cursor, b"WS2_32.dll")

    def put_hint_name(rva, hint, text):
        off = rdata_off + (rva - rdata_rva)
        struct.pack_into("<H", data, off, hint)
        data[off + 2:off + 2 + len(text) + 1] = text + b"\x00"
        return rva + 2 + len(text) + 1

    create_rva = cursor
    cursor = put_hint_name(cursor, 7, b"CreateFileW")
    if cursor % 2:
        cursor += 1
    close_rva = cursor
    cursor = put_hint_name(cursor, 0, b"CloseHandle")
    if cursor % 2:
        cursor += 1
    wsa_rva = cursor
    cursor = put_hint_name(cursor, 3, b"WSAStartup")
    import_off = rdata_off + (import_rva - rdata_rva)
    struct.pack_into("<IIIII", data, import_off, thunk0_rva, 0,
                     0, kernel_rva, iat0_rva)
    struct.pack_into("<IIIII", data, import_off + 20, 0, 0, 0,
                     ws2_rva, thunk1_rva)
    # Third descriptor stays all-zero (terminator).
    thunk0 = [create_rva, (1 << 63) | 42, close_rva, 0]
    for i, value in enumerate(thunk0):
        struct.pack_into("<Q", data,
                         rdata_off + (thunk0_rva - rdata_rva)
                         + i * 8, value)
        struct.pack_into("<Q", data,
                         rdata_off + (iat0_rva - rdata_rva)
                         + i * 8, value)
    for i, value in enumerate([wsa_rva, (1 << 63) | 9, 0]):
        struct.pack_into("<Q", data,
                         rdata_off + (thunk1_rva - rdata_rva)
                         + i * 8, value)
    import_size = 60
    # Data directories: export, import, debug (raw only).
    struct.pack_into("<II", data, opt + 112, export_rva,
                     export_size)
    struct.pack_into("<II", data, opt + 120, import_rva,
                     import_size)
    struct.pack_into("<II", data, opt + 112 + 6 * 8, 0x3000, 28)
    # Sections.
    section_rows = [
        (b".text\x00\x00\x00", 0x180, 0x1000, 0x200, 0x400,
         0x60000020),
        (b".rdata\x00\x00", 0x280, 0x2000, 0x400, 0x600,
         0x40000040),
        (b"/4\x00\x00\x00\x00\x00\x00", 0x300, 0x3000, 0x40,
         0xA00, 0xC0000040),
    ]
    for i, (name, vsize, vaddr, raw_size, raw_ptr,
            chars) in enumerate(section_rows):
        base = sections_off + i * 40
        data[base:base + 8] = name
        struct.pack_into("<IIII", data, base + 8, vsize, vaddr,
                         raw_size, raw_ptr)
        struct.pack_into("<I", data, base + 36, chars)
    data[0x400:0x410] = bytes(range(16))
    # COFF symbols + string table.
    def put_symbol(index, name_field, value, section, typ,
                   storage, aux):
        base = sym_ptr + index * 18
        data[base:base + 8] = name_field
        struct.pack_into("<IhHBB", data, base + 8, value,
                         section, typ, storage, aux)

    put_symbol(0, b"main\x00\x00\x00\x00", 0x1010, 1, 0x20, 2, 0)
    long_symbol_off = 4 + len(long_section)
    put_symbol(1, struct.pack("<II", 0, long_symbol_off),
               0x2000, 2, 0, 3, 0)
    put_symbol(2, b".file\x00\x00\x00", 0, -2, 0, 103, 1)
    data[sym_ptr + 3 * 18:sym_ptr + 4 * 18] = \
        b"aux-record-bytes!!"
    struct.pack_into("<I", data, strtab_off, strtab_size)
    data[strtab_off + 4:strtab_off + 4 + len(long_section)] = \
        long_section
    data[strtab_off + long_symbol_off:
         strtab_off + long_symbol_off + len(long_symbol)] = \
        long_symbol
    facts = dict(
        e_lfanew=e_lfanew, coff=coff, opt=opt,
        sections_off=sections_off, export_rva=export_rva,
        export_size=export_size, import_rva=import_rva,
        import_size=import_size, forwarder_rva=forwarder_rva,
        dll_name_rva=dll_name_rva, thunk0_rva=thunk0_rva,
        iat0_rva=iat0_rva, thunk1_rva=thunk1_rva,
        kernel_rva=kernel_rva, ws2_rva=ws2_rva,
        create_rva=create_rva, close_rva=close_rva,
        wsa_rva=wsa_rva, sym_ptr=sym_ptr,
        long_symbol_off=long_symbol_off)
    return bytes(data), facts


PE_DUMP = BINFMT_HEADER + """
let loaded=binfmt_pe_read_file(arg(1),268435456);
if loaded.is_err() {print("err");print(loaded.unwrap_err());}
else {
    let reader=loaded.take();
    print(reader.kind());
    print(reader.length());
    let hr=reader.pe_header();
    if hr.is_err() {print("err");print(hr.unwrap_err());}
    else {
        let hd=hr.unwrap();
        print(hd.machine);print(hd.num_sections);
        print(hd.timestamp);print(hd.symbol_table_ptr);
        print(hd.num_symbols);print(hd.optional_header_size);
        print(hd.characteristics);print(hd.magic);
        print(hd.entry_rva);print(hd.image_base);
        print(hd.section_alignment);print(hd.file_alignment);
        print(hd.size_of_image);print(hd.size_of_headers);
        print(hd.subsystem);print(hd.dll_characteristics);
        print(hd.num_data_directories);print(hd.coff_offset);
        print(hd.optional_offset);print(hd.sections_offset);
        for i in range(0,hd.num_sections) {
            p_str(reader.pe_section_name(i));
            let sr=reader.pe_section(i);
            if sr.is_err() {print("err");print(sr.unwrap_err());}
            else {
                let sh=sr.unwrap();
                print(sh.virtual_size);print(sh.virtual_address);
                print(sh.raw_size);print(sh.raw_ptr);
                print(sh.characteristics);
            }
            let dr=reader.pe_section_data(i);
            if dr.is_err() {print("err");print(dr.unwrap_err());}
            else {let bytes=dr.take();print(bytes.length());}
        }
    }
    for i in range(0,16) {
        let dr=reader.pe_data_directory(i);
        if dr.is_err() {print("err");print(dr.unwrap_err());}
        else {
            let dir=dr.unwrap();
            print(dir.rva);print(dir.size);
        }
    }
    p_ll(reader.pe_export_count());
    p_str(reader.pe_export_dll_name());
    for i in range(0,4) {
        let er=reader.pe_export(i);
        if er.is_err() {print("err");print(er.unwrap_err());}
        else {
            let entry=er.unwrap();
            print(entry.ordinal);print(entry.rva);
            print(entry.is_forwarder);
        }
        p_str(reader.pe_export_name(i));
        p_str(reader.pe_export_forwarder(i));
    }
    p_ll(reader.pe_import_count());
    for d in range(0,2) {
        let dr=reader.pe_import_descriptor(d);
        if dr.is_err() {print("err");print(dr.unwrap_err());}
        else {
            let desc=dr.unwrap();
            print(desc.original_first_thunk);
            print(desc.timestamp);print(desc.forwarder_chain);
            print(desc.name_rva);print(desc.first_thunk);
        }
        p_str(reader.pe_import_name(d));
        p_ll(reader.pe_import_entry_count(d));
        for j in range(0,3) {
            let er=reader.pe_import_entry(d,j);
            if er.is_err() {print("err");print(er.unwrap_err());}
            else {
                let entry=er.unwrap();
                print(entry.ordinal_flag);print(entry.ordinal);
                print(entry.hint);print(entry.name_rva);
            }
            p_str(reader.pe_import_entry_name(d,j));
        }
    }
    p_ll(reader.pe_coff_symbol_count());
    for i in range(0,4) {
        let sr=reader.pe_coff_symbol(i);
        if sr.is_err() {print("err");print(sr.unwrap_err());}
        else {
            let sym=sr.unwrap();
            print(sym.name_is_offset);print(sym.name_offset);
            print(sym.value);print(sym.section_number);
            print(sym.symbol_type);print(sym.storage_class);
            print(sym.aux_count);
        }
        p_str(reader.pe_coff_symbol_name(i));
    }
    p_ull(reader.pe_rva_to_offset(0));
    p_ull(reader.pe_rva_to_offset(256));
    p_ull(reader.pe_rva_to_offset(4096));
    p_ull(reader.pe_rva_to_offset(8192));
    p_ull(reader.pe_rva_to_offset(12416));
    p_ull(reader.pe_rva_to_offset(39321));
}
"""


def pe_expected(data, facts):
    lines = ["2", str(len(data))]
    header = [0x8664, 3, 0x5E2A5A00, facts["sym_ptr"], 4, 240,
              0x2022, 0x20B, 0x1010, 0x140000000, 0x1000, 0x200,
              0x4000, 0x200, 3, 0x8160, 16, facts["coff"],
              facts["opt"], facts["sections_off"]]
    lines += [str(v) for v in header]
    sections = [
        (".text", 0x180, 0x1000, 0x200, 0x400, 0x60000020),
        (".rdata", 0x280, 0x2000, 0x400, 0x600, 0x40000040),
        ("long_section_name", 0x300, 0x3000, 0x40, 0xA00,
         0xC0000040),
    ]
    for name, vsize, vaddr, raw_size, raw_ptr, chars in sections:
        lines += [str(len(name)), name, str(vsize), str(vaddr),
                  str(raw_size), str(raw_ptr), str(chars),
                  str(raw_size)]
    directories = [(facts["export_rva"], facts["export_size"]),
                   (facts["import_rva"], facts["import_size"])] \
        + [(0, 0)] * 4 + [(0x3000, 28)] + [(0, 0)] * 9
    for rva, size in directories:
        lines += [str(rva), str(size)]
    lines.append("4")
    lines += ["13", "synthetic.dll"]
    exports = [
        (1, 0x1010, 0, "AlphaFunc", None),
        (2, 0x1020, 0, "BetaFunc", None),
        (3, facts["forwarder_rva"], 1, None,
         "OTHERDLL.ForwardedFunc"),
        (4, 0x1030, 0, "DeltaFunc", None),
    ]
    for ordinal, rva, fwd, name, fwd_name in exports:
        lines += [str(ordinal), str(rva), str(fwd)]
        lines += [str(len(name)), name] if name else ["err", "5"]
        lines += [str(len(fwd_name)), fwd_name] if fwd_name \
            else ["err", "5"]
    lines.append("2")
    imports = [
        (facts["thunk0_rva"], 0, 0, facts["kernel_rva"],
         facts["iat0_rva"], "KERNEL32.dll", 3,
         [(0, 0, 7, facts["create_rva"], "CreateFileW"),
          (1, 42, 0, 0, None),
          (0, 0, 0, facts["close_rva"], "CloseHandle")]),
        (0, 0, 0, facts["ws2_rva"], facts["thunk1_rva"],
         "WS2_32.dll", 2,
         [(0, 0, 3, facts["wsa_rva"], "WSAStartup"),
          (1, 9, 0, 0, None),
          None]),
    ]
    for oft, ts, fwd, name_rva, ft, dll, count, entries \
            in imports:
        lines += [str(oft), str(ts), str(fwd), str(name_rva),
                  str(ft), str(len(dll)), dll, str(count)]
        for entry in entries:
            if entry is None:
                lines += ["err", "5", "err", "5"]
            else:
                flag, ordinal, hint, nrva, name = entry
                lines += [str(flag), str(ordinal), str(hint),
                          str(nrva)]
                lines += [str(len(name)), name] if name \
                    else ["err", "5"]
    lines.append("4")
    symbols = [
        (0, 0, 0x1010, 1, 0x20, 2, 0, "main"),
        (1, facts["long_symbol_off"], 0x2000, 2, 0, 3, 0,
         "a_very_long_symbol_name"),
        (0, 0, 0, -2, 0, 103, 1, ".file"),
    ]
    for row in symbols:
        lines += [str(v) for v in row[:7]]
        lines += [str(len(row[7])), row[7]]
    # Aux record: raw bytes are not a valid symbol name field;
    # name_is_offset depends on its first 4 bytes ("aux-").
    aux = b"aux-record-bytes!!"
    value, section, typ, storage, aux_count = struct.unpack_from(
        "<IhHBB", aux, 8)
    lines += ["0", "0", str(value), str(section), str(typ),
              str(storage), str(aux_count), "8", "aux-reco"]
    lines += ["0", "256", str(0x400), str(0x600),
              "err", "1", "err", "5"]
    return lines


def test_binfmt(h):
    tmp = h.tmp
    # System binaries: snapshot bytes, Nox reads the copy,
    # Python oracle parses the same bytes.
    candidates = [ROOT / "nxc", Path("/bin/ls"),
                  Path(sys.executable).resolve()]
    libc = Path("/lib/x86_64-linux-gnu/libc.so.6")
    if libc.exists():
        candidates.append(libc)
    seen = set()
    binaries = []
    for path in candidates:
        if path.exists() and str(path) not in seen:
            seen.add(str(path))
            binaries.append(path)
    check("binfmt system binaries found", len(binaries) >= 3,
          str(binaries))
    elf_exe = h.build("binfmt_elf_dump", ELF_DUMP)
    for i, path in enumerate(binaries):
        data = path.read_bytes()
        if data[:4] != b"\x7fELF":
            check(f"binfmt {path.name} is ELF", False,
                  "not ELF, skipped would hide a gap")
            continue
        copy = tmp / f"sysbin{i}.bin"
        copy.write_bytes(data)
        expected, oracle = elf_expected(data)
        h.expect_lines_exe(f"binfmt_elf_{i}", elf_exe,
                           expected, args=[str(copy)])
        diff_cases["binfmt"] += len(expected)
        print(f"binfmt ELF {path}: {len(data)} bytes, "
              f"{oracle['header']['shnum']} sections, "
              f"{oracle['header']['phnum']} phdrs, dynsym "
              f"{len(oracle['dynsym'] or [])}, symtab "
              f"{len(oracle['symtab']) if oracle['symtab'] is not None else 'absent'}")
    # readelf cross-check on the first binary.
    readelf = shutil.which("readelf")
    check("readelf available", readelf is not None, "")
    if readelf and binaries:
        data = binaries[0].read_bytes()
        oracle = elf_oracle(data)
        out = subprocess.run(
            [readelf, "-W", "-h", "-s", str(binaries[0])],
            capture_output=True, text=True, timeout=120).stdout
        import re
        m = re.search(r"Number of program headers:\s+(\d+)", out)
        check("readelf phnum agrees",
              m is not None
              and int(m.group(1)) == oracle["header"]["phnum"],
              out[:400])
        m = re.search(r"Number of section headers:\s+(\d+)", out)
        check("readelf shnum agrees",
              m is not None
              and int(m.group(1)) == oracle["header"]["shnum"],
              out[:400])
        m = re.search(r"Entry point address:\s+0x([0-9a-f]+)",
                      out)
        check("readelf entry agrees",
              m is not None
              and int(m.group(1), 16)
              == oracle["header"]["entry"], out[:400])
        for table, syms in ((".dynsym", oracle["dynsym"]),
                            (".symtab", oracle["symtab"])):
            m = re.search(
                r"Symbol table '" + re.escape(table)
                + r"' contains (\d+) entries", out)
            if syms is None:
                check(f"readelf {table} absent agrees",
                      m is None, "")
            else:
                check(f"readelf {table} count agrees",
                      m is not None
                      and int(m.group(1)) == len(syms),
                      f"readelf {m.group(1) if m else None} "
                      f"oracle {len(syms)}")
        diff_cases["binfmt"] += 5
    # Synthetic ELF variants.
    for name, data in [("elf_be", make_elf_be(False)),
                       ("elf_be_extended", make_elf_be(True)),
                       ("elf_symtab", make_elf_symtab())]:
        path = tmp / f"{name}.bin"
        path.write_bytes(data)
        expected, _ = elf_expected(data)
        h.expect_lines_exe(f"binfmt_{name}", elf_exe,
                           expected, args=[str(path)])
        diff_cases["binfmt"] += len(expected)
    # Synthetic PE32+.
    pe_data, facts = make_pe()
    pe_path = tmp / "synthetic_pe.bin"
    pe_path.write_bytes(pe_data)
    expected = pe_expected(pe_data, facts)
    h.expect_lines("binfmt_pe", PE_DUMP, expected,
                   args=[str(pe_path)])
    diff_cases["binfmt"] += len(expected)
    objdump = shutil.which("objdump")
    check("objdump available", objdump is not None, "")
    if objdump:
        out = subprocess.run([objdump, "-x", "-p",
                              str(pe_path)],
                             capture_output=True, text=True,
                             timeout=120)
        text = out.stdout + out.stderr
        for needle in (".text", ".rdata", "KERNEL32.dll",
                       "WS2_32.dll", "CreateFileW"):
            check(f"objdump PE sees {needle}",
                  needle in text, text[:600])
        diff_cases["binfmt"] += 5
    test_binfmt_malformed(h, pe_data, facts)


def test_binfmt_malformed(h, pe_data, facts):
    tmp = h.tmp
    elf_be = bytearray(make_elf_be(False))
    elf_sym = bytearray(make_elf_symtab())

    def mutated(base, offset, blob):
        data = bytearray(base)
        data[offset:offset + len(blob)] = blob
        return bytes(data)

    cases = []
    # (name, bytes, Nox statements, expected lines)
    def case(name, data, statements, expected):
        cases.append((name, data, statements, expected))

    kind_elf_pe = ("""
    print(reader.kind());
    let hr=reader.elf_header();
    if hr.is_err() {print("err");print(hr.unwrap_err());}
    else {print("ok");}
    let pr=reader.pe_header();
    if pr.is_err() {print("err");print(pr.unwrap_err());}
    else {print("ok");}
""")
    case("empty", b"", kind_elf_pe,
         ["0", "err", "1", "err", "1"])
    case("text", b"hello world, not a binary format. " * 4,
         kind_elf_pe, ["0", "err", "2", "err", "2"])
    case("macho_magic",
         bytes([0xCF, 0xFA, 0xED, 0xFE]) + bytes(60),
         kind_elf_pe, ["3", "err", "2", "err", "2"])
    case("elf_truncated", b"\x7fELF\x02\x01\x01" + bytes(3),
         kind_elf_pe, ["1", "err", "1", "err", "1"])
    case("elf32", mutated(elf_be, 4, b"\x01"), kind_elf_pe,
         ["1", "err", "3", "err", "2"])
    case("elf_bad_data", mutated(elf_be, 5, b"\x09"),
         kind_elf_pe, ["1", "err", "2", "err", "2"])
    case("elf_bad_version", mutated(elf_be, 6, b"\x00"),
         kind_elf_pe, ["1", "err", "2", "err", "2"])
    case("elf_small_ehsize",
         mutated(elf_be, 52, struct.pack(">H", 32)),
         kind_elf_pe, ["1", "err", "4", "err", "2"])
    case("elf_bad_phentsize",
         mutated(elf_be, 54, struct.pack(">H", 55)),
         kind_elf_pe, ["1", "err", "4", "err", "2"])
    case("elf_shoff_beyond",
         mutated(elf_be, 40, struct.pack(">Q", 10**6)),
         kind_elf_pe, ["1", "err", "1", "err", "2"])
    case("elf_sections_truncated", bytes(elf_be[:160 + 32]),
         kind_elf_pe, ["1", "err", "1", "err", "2"])
    case("elf_shstrndx_range",
         mutated(elf_be, 62, struct.pack(">H", 99)),
         kind_elf_pe, ["1", "err", "4", "err", "2"])
    # .text name_offset beyond the string table.
    data = mutated(elf_be, 160 + 64,
                   struct.pack(">I", 9999))
    case("elf_name_offset", data,
         'p_str(reader.elf_section_name(1));', ["err", "6"])
    # String table with no NUL anywhere.
    data = bytearray(elf_be)
    for i in range(136, 136 + 17):
        data[i] = 65
    case("elf_name_no_nul", bytes(data),
         'p_str(reader.elf_section_name(1));', ["err", "6"])
    # Section data: NOBITS and out-of-file range.
    shoff_sym = struct.unpack_from("<Q", elf_sym, 40)[0]
    data = mutated(elf_sym, shoff_sym + 64 + 4,
                   struct.pack("<I", 8))
    case("elf_nobits_data", data,
         'p_str(reader.elf_section_data(1));', ["err", "4"])
    data = mutated(elf_sym, shoff_sym + 64 + 24,
                   struct.pack("<Q", 10**6))
    case("elf_data_beyond", data,
         'p_str(reader.elf_section_data(1));', ["err", "1"])
    # Symtab entry size / size / name offset.
    data = mutated(elf_sym, shoff_sym + 2 * 64 + 56,
                   struct.pack("<Q", 23))
    case("elf_symtab_entsize", data,
         'p_ll(reader.elf_symtab_count());', ["err", "4"])
    data = mutated(elf_sym, shoff_sym + 2 * 64 + 32,
                   struct.pack("<Q", 73))
    case("elf_symtab_size", data,
         'p_ll(reader.elf_symtab_count());', ["err", "4"])
    symtab_off = struct.unpack_from(
        "<Q", elf_sym, shoff_sym + 2 * 64 + 24)[0]
    data = mutated(elf_sym, symtab_off + 24,
                   struct.pack("<I", 9999))
    case("elf_symbol_name_offset", data,
         'p_str(reader.elf_symtab_name(1));', ["err", "6"])
    case("elf_no_dynsym", bytes(elf_sym),
         'p_ll(reader.elf_dynsym_count());', ["err", "5"])
    # PE negatives.
    case("pe_truncated", b"MZ" + bytes(28), kind_elf_pe,
         ["2", "err", "2", "err", "1"])
    case("pe_lfanew_negative",
         mutated(pe_data, 60, struct.pack("<I", 0xFFFFFFFF)),
         kind_elf_pe, ["2", "err", "2", "err", "4"])
    case("pe_lfanew_beyond",
         mutated(pe_data, 60, struct.pack("<I", 10**6)),
         kind_elf_pe, ["2", "err", "2", "err", "1"])
    case("pe_bad_sig",
         mutated(pe_data, facts["e_lfanew"], b"PX"),
         kind_elf_pe, ["2", "err", "2", "err", "2"])
    case("pe32_magic",
         mutated(pe_data, facts["opt"],
                 struct.pack("<H", 0x10B)),
         kind_elf_pe, ["2", "err", "2", "err", "3"])
    case("pe_small_opt",
         mutated(pe_data, facts["coff"] + 16,
                 struct.pack("<H", 100)),
         kind_elf_pe, ["2", "err", "2", "err", "4"])
    case("pe_too_many_sections",
         mutated(pe_data, facts["coff"] + 2,
                 struct.pack("<H", 97)),
         kind_elf_pe, ["2", "err", "2", "err", "4"])
    case("pe_sections_truncated",
         pe_data[:facts["sections_off"] + 20], kind_elf_pe,
         ["2", "err", "2", "err", "1"])
    case("pe_export_unmapped",
         mutated(pe_data, facts["opt"] + 112,
                 struct.pack("<I", 0x9000)),
         'p_ll(reader.pe_export_count());', ["err", "5"])
    # num_names (export dir +24) above num_functions.
    data = mutated(pe_data, 0x600 + 24, struct.pack("<I", 99))
    case("pe_export_names_over", data,
         'p_ll(reader.pe_export_count());', ["err", "4"])
    case("pe_import_name_unmapped",
         mutated(pe_data, 0x600 + 0x100 + 12,
                 struct.pack("<I", 0x9000)),
         'p_str(reader.pe_import_name(0));', ["err", "5"])
    # First thunk entry points at an unmapped hint/name.
    data = mutated(pe_data,
                   0x600 + (facts["thunk0_rva"] - 0x2000),
                   struct.pack("<Q", 0x9000))
    case("pe_thunk_name_unmapped", data,
         'let er=reader.pe_import_entry(0,0);'
         'if er.is_err() {print("err");print(er.unwrap_err());}'
         'else {print("ok");}', ["err", "5"])
    case("pe_coff_count_truncated",
         mutated(pe_data, facts["coff"] + 12,
                 struct.pack("<I", 10**6)),
         'p_ll(reader.pe_coff_symbol_count());', ["err", "1"])
    # Long symbol name offset beyond the string table.
    data = mutated(pe_data, facts["sym_ptr"] + 18 + 4,
                   struct.pack("<I", 9999))
    case("pe_coff_name_offset", data,
         'p_str(reader.pe_coff_symbol_name(1));', ["err", "6"])
    # Long section name offset beyond the string table.
    data = bytearray(pe_data)
    base = facts["sections_off"] + 2 * 40
    data[base:base + 8] = b"/9999\x00\x00\x00"
    case("pe_section_name_offset", bytes(data),
         'p_str(reader.pe_section_name(2));', ["err", "6"])
    # Fewer declared directories than queried.
    data = mutated(pe_data, facts["opt"] + 108,
                   struct.pack("<I", 2))
    case("pe_directory_undeclared", data,
         'let dr=reader.pe_data_directory(5);'
         'if dr.is_err() {print("err");print(dr.unwrap_err());}'
         'else {print("ok");}', ["err", "5"])
    case("pe_directory_index_range", pe_data,
         'let dr=reader.pe_data_directory(16);'
         'if dr.is_err() {print("err");print(dr.unwrap_err());}'
         'else {print("ok");}', ["err", "5"])
    case("pe_no_exports",
         mutated(pe_data, facts["opt"] + 112,
                 struct.pack("<II", 0, 0)),
         'p_ll(reader.pe_export_count());', ["err", "5"])
    case("pe_no_imports",
         mutated(pe_data, facts["opt"] + 120,
                 struct.pack("<II", 0, 0)),
         'p_ll(reader.pe_import_count());', ["err", "5"])

    lines = [BINFMT_HEADER]
    expected = []
    for case_index, (name, data, statements, want) in \
            enumerate(cases):
        path = tmp / f"malformed_{name}.bin"
        path.write_bytes(data)
        body = statements.replace(
            "reader", f"reader{case_index}").replace(
            "let hr=", f"let hr{case_index}=").replace(
            "hr.is_err()", f"hr{case_index}.is_err()").replace(
            "hr.unwrap_err()",
            f"hr{case_index}.unwrap_err()").replace(
            "let pr=", f"let pr{case_index}=").replace(
            "pr.is_err()", f"pr{case_index}.is_err()").replace(
            "pr.unwrap_err()",
            f"pr{case_index}.unwrap_err()").replace(
            "let er=", f"let er{case_index}=").replace(
            "er.is_err()", f"er{case_index}.is_err()").replace(
            "er.unwrap_err()",
            f"er{case_index}.unwrap_err()").replace(
            "let dr=", f"let dr{case_index}=").replace(
            "dr.is_err()", f"dr{case_index}.is_err()").replace(
            "dr.unwrap_err()",
            f"dr{case_index}.unwrap_err()")
        lines.append(f"""
let loaded{case_index}=binfmt_pe_read_file("{path}",268435456);
if loaded{case_index}.is_err() {{
    print("err");print(loaded{case_index}.unwrap_err());
}}else {{
    let reader{case_index}=loaded{case_index}.take();
    {body}
}}
""")
        expected += want
    # Loader errors.
    lines.append("""
let loaded_a=binfmt_pe_read_file("/nonexistent/item15.bin",1024);
if loaded_a.is_err() {print("err");print(loaded_a.unwrap_err());}
else {print("ok");}
let loaded_b=binfmt_pe_read_file(arg(1),16);
if loaded_b.is_err() {print("err");print(loaded_b.unwrap_err());}
else {print("ok");}
let loaded_c=binfmt_pe_read_file(arg(1),0);
if loaded_c.is_err() {print("err");print(loaded_c.unwrap_err());}
else {print("ok");}
""")
    expected += ["err", "7", "err", "4", "err", "4"]
    pe_path = tmp / "synthetic_pe.bin"
    h.expect_lines("binfmt_malformed", "\n".join(lines),
                   expected, args=[str(pe_path)])
    diff_cases["binfmt"] += len(expected)
    print(f"binfmt malformed cases: {len(cases) + 3}")


# ---------------------------------------------------------------- blas

if __name__ == "__main__":
    sys.exit(common.run_suite(
        "binfmt", [("binfmt", test_binfmt)]))
