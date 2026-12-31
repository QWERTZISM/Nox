# `std/cli_core.nx`

Import: `import "std/cli_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 64 methods.

- `function cli_exit_error` — `function cli_exit_error():int {return 2;}`
- `function cli_exit_help` — `function cli_exit_help():int {return 1007;}`
- `function cli_exit_version` — `function cli_exit_version():int {return 1008;}`
- `function cli_exit_spec` — `function cli_exit_spec():int {return 22;}`
- `function cli_dest_of` — `function cli_dest_of(name:string):string {`
- `function cli_is_negative_number` — `function cli_is_negative_number(token:string):bool {`
- `function cli_is_option_like` — `function cli_is_option_like(token:string):bool {`
- `function cli_metavar_of` — `function cli_metavar_of(dest:string):string {`
- `function cli_fn_name` — `function cli_fn_name(prog:string):string {`
- `function cli_sq` — `function cli_sq(text:string):string {`
- `function cli_name_ok` — `function cli_name_ok(name:string):bool {`
- `function cli_env_name_ok` — `function cli_env_name_ok(name:string):bool {`
- `function cli_bool_text` — `function cli_bool_text(value:string):long long {`
- `class CliSpec` — `class CliSpec {`

## Methods

- `is_positional():bool`
- `takes_value():bool`
- `display_metavar():string`
- `clone():CliArg`
- `arg_clone(index:long long):CliArg`
- `replace_arg(index:long long, value:CliArg):void`
- `clone():CliCommand`
- `get_string_or(name:string, fallback:string):String`
- `get_all(name:string):Vector<String>`
- `get_int(name:string):Result<long long,int>`
- `get_double(name:string):Result<double,int>`
- `get_bool(name:string):bool`
- `has(name:string):bool`
- `source(name:string):String`
- `clone():CliResult`
- `prog_name():String`
- `version_text():String`
- `command_count():long long`
- `last_error():String`
- `cmd_at(index:long long):CliCommand`
- `cmd_replace(index:long long, value:CliCommand):void`
- `valid_cmd(index:long long):bool`
- `add_command(parent:long long, name:string, help_text:string):long long`
- `add_alias(cmd:long long, alias:string):bool`
- `set_subcommand_required( cmd:long long,required:bool):bool`
- `push_arg(cmd:long long, spec_arg:CliArg):long long`
- `add_option(cmd:long long,name:string, short_name:string,value_type:string, help_text:string):long long`
- `add_flag(cmd:long long,name:string, short_name:string,help_text:string):long long`
- `add_flag_false(cmd:long long, name:string,short_name:string, help_text:string):long long`
- `add_count(cmd:long long,name:string, short_name:string,help_text:string):long long`
- `add_append(cmd:long long,name:string, short_name:string,value_type:string, help_text:string):long long`
- `add_positional(cmd:long long, name:string,value_type:string, help_text:string):long long`
- `add_positional_optional(cmd:long long, name:string,value_type:string, help_text:string):long long`
- `add_variadic(cmd:long long, name:string,value_type:string,required:bool, help_text:string):long long`
- `mutate_arg(cmd:long long, index:long long,field:string, value:string,flag:bool):bool`
- `arg_required(cmd:long long, index:long long,required:bool):bool`
- `arg_default(cmd:long long, index:long long,value:string):bool`
- `arg_env(cmd:long long,index:long long, var_name:string):bool`
- `arg_global(cmd:long long, index:long long,global_arg:bool):bool`
- `arg_metavar(cmd:long long, index:long long,metavar:string):bool`
- `arg_dest(cmd:long long,index:long long, dest:string):bool`
- `arg_nargs(cmd:long long, index:long long,nargs:string, const_value:string):bool`
- `arg_choices(cmd:long long, index:long long, choices:Vector<string>):bool`
- `children_of(cmd:long long):Vector<long long>`
- `find_child(cmd:long long, token:string):long long`
- `command_path(cmd:long long):String`
- `spec_fail(message:string):Result<long long,int>`
- `validate_spec():Result<long long,int>`
- `visible_packed(cmd:long long):Vector<long long>`
- `packed_arg(packed:long long):CliArg`
- `find_option(cmd:long long, token:string):long long`
- `usage_line(cmd:long long):String`
- `arg_help_suffix(spec_arg:CliArg):String`
- `format_usage(cmd:long long):String`
- `format_help(cmd:long long):String`
- `prog_path(cmd:long long):String`
- `command_words( cmd:long long):Vector<string>`
- `value_options():Vector<long long>`
- `joined_words( words:Vector<string>):String`
- `completion_bash():String`
- `zsh_desc(text:string):string`
- `completion_zsh():String`
- `completion_fish():String`
- `completion( shell:string):Result<String,int>`
