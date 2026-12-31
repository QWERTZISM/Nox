# `std/nx/csv.nx`

Import: `import "std/nx/csv.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 0 methods.

- `function csv_parse_text` — `function csv_parse_text(text:string):Result<Vector<Vector<String>>,int> {`
- `function csv_parse` — `function csv_parse(text:String):Result<Vector<Vector<String>>,int> {`
- `function csv_parse_delim` — `function csv_parse_delim(text:String,delim:unsigned char):Result<Vector<Vector<String>>,int> {`
- `function csv_format_row` — `function csv_format_row(row:Vector<String>):String {`
- `function csv_format_row_delim` — `function csv_format_row_delim(row:Vector<String>,delim:unsigned char):String {`
- `function csv_format` — `function csv_format(rows:Vector<Vector<String>>):String {`
