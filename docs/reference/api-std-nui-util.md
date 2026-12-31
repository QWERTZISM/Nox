# `std/nui/util.nx`

Import: `import "std/nui/util.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 43 top-level, 0 methods.

- `function nui_hash_label` — `function nui_hash_label(text:string,seed:int):int {`
- `function nui_format_double` — `function nui_format_double(v:double,decimals:int):String {`
- `function if_bool` — `function if_bool(cond:bool,a:double,b:double):double {`
- `function nui_apply_edit` — `function nui_apply_edit(text:string,lo:int,hi:int,code:int):String {`
- `function nui_lower_byte` — `function nui_lower_byte(b:int):int {`
- `function nui_contains_ci` — `function nui_contains_ci(text:string,query:string):bool {`
- `function nui_fuzzy_score` — `function nui_fuzzy_score(text:string,query:string):int {`
- `function nui_is_leap` — `function nui_is_leap(year:int):bool {`
- `function nui_days_in_month` — `function nui_days_in_month(year:int,month:int):int {`
- `function nui_weekday` — `function nui_weekday(year:int,month:int,day:int):int {`
- `function nui_month_name` — `function nui_month_name(month:int):string {`
- `function nui_count_lines` — `function nui_count_lines(text:string):int {`
- `function nui_line_start` — `function nui_line_start(text:string,cursor:int):int {`
- `function nui_line_end` — `function nui_line_end(text:string,cursor:int):int {`
- `function nui_line_of` — `function nui_line_of(text:string,cursor:int):int {`
- `function nui_get_line` — `function nui_get_line(text:string,index:int):string {`
- `function nui_move_line` — `function nui_move_line(text:string,cursor:int,delta:int):int {`
- `function nui_line_offset` — `function nui_line_offset(text:string,line:int,x:double):int {`
- `function nui_split_options` — `function nui_split_options(text:string):Vector<string> {`
- `function join2` — `function join2(a:string,b:string):string {`
- `function if_int` — `function if_int(cond:bool,a:int,b:int):int {`
- `function nui_sin` — `function nui_sin(x:double):double {`
- `function nui_cos` — `function nui_cos(x:double):double {`
- `function nui_atan` — `function nui_atan(z:double):double {`
- `function nui_atan2` — `function nui_atan2(y:double,x:double):double {`
- `function nui_chart_color` — `function nui_chart_color(index:int):int {`
- `function nui_split_tab` — `function nui_split_tab(line:string):Vector<string> {`
- `function nui_parse_double` — `function nui_parse_double(text:string):double {`
- `function nui_is_number` — `function nui_is_number(text:string):bool {`
- `function nui_parse_values` — `function nui_parse_values(text:string):Vector<double> {`
- `function nui_values_min` — `function nui_values_min(text:string):double {`
- `function nui_values_max` — `function nui_values_max(text:string):double {`
- `function nui_str_cmp` — `function nui_str_cmp(a:string,b:string):int {`
- `function nui_cell` — `function nui_cell(rows:string,row:int,col:int):string {`
- `function nui_cell_cmp` — `function nui_cell_cmp(rows:string,a:int,b:int,col:int,asc:bool):int {`
- `function nui_sorted_rows` — `function nui_sorted_rows(rows:string,col:int,asc:bool):Vector<int> {`
- `function nui_key_cmp` — `function nui_key_cmp(ca:string,cb:string,asc:bool):int {`
- `function nui_initials` — `function nui_initials(name:string):string {`
- `function nui_starts_with` — `function nui_starts_with(text:string,prefix:string):bool {`
- `function nui_strip_bold` — `function nui_strip_bold(text:string):string {`
- `function nui_is_keyword` — `function nui_is_keyword(tok:string):bool {`
- `function nui_diff_rows` — `function nui_diff_rows(old_text:string,new_text:string):Vector<string> {`
- `function nui_json_pretty` — `function nui_json_pretty(json:string):string {`
