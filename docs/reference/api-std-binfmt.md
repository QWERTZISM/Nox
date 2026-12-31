# `std/binfmt.nx`

Import: `import "std/binfmt.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 15 methods.

- `struct BinfmtElf64Header` — `struct BinfmtElf64Header {`
- `struct BinfmtElf64ProgramHeader` — `struct BinfmtElf64ProgramHeader {`
- `struct BinfmtElf64SectionHeader` — `struct BinfmtElf64SectionHeader {`
- `struct BinfmtElf64Symbol` — `struct BinfmtElf64Symbol {`
- `struct BinfmtPeHeader` — `struct BinfmtPeHeader {`
- `struct BinfmtPeSection` — `struct BinfmtPeSection {`
- `struct BinfmtPeDataDirectory` — `struct BinfmtPeDataDirectory {`
- `struct BinfmtPeExport` — `struct BinfmtPeExport {`
- `struct BinfmtPeImportDescriptor` — `struct BinfmtPeImportDescriptor {`
- `struct BinfmtPeImportEntry` — `struct BinfmtPeImportEntry {`
- `struct BinfmtPeCoffSymbol` — `struct BinfmtPeCoffSymbol {`
- `class BinfmtReader` — `class BinfmtReader {`
- `function binfmt_load_bytes` — `function binfmt_load_bytes(path:string,limit:long long) :Result<String,int> {`
- `function binfmt_read_file` — `function binfmt_read_file(path:string,limit:long long) :Result<BinfmtReader,int> {`

## Methods

- `length():long long`
- `kind():long long`
- `byte_range(off:long long, count:long long):Result<String,int>`
- `elf_header() :Result<BinfmtElf64Header,int>`
- `elf_program_header(index:long long) :Result<BinfmtElf64ProgramHeader,int>`
- `elf_section_header(index:long long) :Result<BinfmtElf64SectionHeader,int>`
- `elf_section_name(index:long long) :Result<String,int>`
- `elf_section_by_name(name:string) :Result<long long,int>`
- `elf_section_data(index:long long) :Result<String,int>`
- `elf_dynsym_count() :Result<long long,int>`
- `elf_dynsym(index:long long) :Result<BinfmtElf64Symbol,int>`
- `elf_dynsym_name(index:long long) :Result<String,int>`
- `elf_symtab_count() :Result<long long,int>`
- `elf_symtab(index:long long) :Result<BinfmtElf64Symbol,int>`
- `elf_symtab_name(index:long long) :Result<String,int>`
