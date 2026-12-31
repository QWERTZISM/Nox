# `std/binfmt_pe.nx`

Import: `import "std/binfmt_pe.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 20 methods.

- `class BinfmtPeReader` — `class BinfmtPeReader extends BinfmtReader {`
- `function binfmt_pe_read_file` — `function binfmt_pe_read_file(path:string,limit:long long) :Result<BinfmtPeReader,int> {`

## Methods

- `pe_header() :Result<BinfmtPeHeader,int>`
- `pe_section(index:long long) :Result<BinfmtPeSection,int>`
- `pe_section_name(index:long long) :Result<String,int>`
- `pe_section_data(index:long long) :Result<String,int>`
- `pe_data_directory(index:long long) :Result<BinfmtPeDataDirectory,int>`
- `pe_rva_to_offset( rva:unsigned long long) :Result<unsigned long long,int>`
- `pe_export_count() :Result<long long,int>`
- `pe_export_dll_name() :Result<String,int>`
- `pe_export(index:long long) :Result<BinfmtPeExport,int>`
- `pe_export_name(index:long long) :Result<String,int>`
- `pe_export_forwarder(index:long long) :Result<String,int>`
- `pe_import_count() :Result<long long,int>`
- `pe_import_descriptor(index:long long) :Result<BinfmtPeImportDescriptor,int>`
- `pe_import_name(index:long long) :Result<String,int>`
- `pe_import_entry_count( descriptor_index:long long) :Result<long long,int>`
- `pe_import_entry( descriptor_index:long long,entry_index:long long) :Result<BinfmtPeImportEntry,int>`
- `pe_import_entry_name( descriptor_index:long long,entry_index:long long) :Result<String,int>`
- `pe_coff_symbol_count() :Result<long long,int>`
- `pe_coff_symbol(index:long long) :Result<BinfmtPeCoffSymbol,int>`
- `pe_coff_symbol_name(index:long long) :Result<String,int>`
