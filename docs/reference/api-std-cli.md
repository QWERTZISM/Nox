# `std/cli.nx`

Import: `import "std/cli.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 38 methods.

- `class CliApp` — `class CliApp {`
- `function cli_argv` — `function cli_argv():Vector<String> {`

## Methods

- `prog_name():String`
- `version_text():String`
- `command_count():long long`
- `last_error():String`
- `clone():CliApp`
- `add_command(parent:long long, name:string, help_text:string):long long`
- `add_alias(cmd:long long, alias:string):bool`
- `set_subcommand_required(cmd:long long,required:bool):bool`
- `add_option(cmd:long long,name:string, short_name:string,value_type:string, help_text:string):long long`
- `add_flag(cmd:long long,name:string, short_name:string,help_text:string):long long`
- `add_flag_false(cmd:long long, name:string,short_name:string, help_text:string):long long`
- `add_count(cmd:long long,name:string, short_name:string,help_text:string):long long`
- `add_append(cmd:long long,name:string, short_name:string,value_type:string, help_text:string):long long`
- `add_positional(cmd:long long, name:string,value_type:string, help_text:string):long long`
- `add_positional_optional(cmd:long long, name:string,value_type:string, help_text:string):long long`
- `add_variadic(cmd:long long, name:string,value_type:string,required:bool, help_text:string):long long`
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
- `validate_spec():Result<long long,int>`
- `format_usage(cmd:long long):String`
- `format_help(cmd:long long):String`
- `completion_bash():String`
- `completion_zsh():String`
- `completion_fish():String`
- `completion(shell:string):Result<String,int>`
- `parse( argv:Vector<String>):Result<CliResult,int>`
- `parse_known( argv:Vector<String>):Result<CliResult,int>`
- `parse_with_env(argv:Vector<String>, env_pairs:Vector<String>):Result<CliResult,int>`
- `parse_known_with_env( argv:Vector<String>, env_pairs:Vector<String>):Result<CliResult,int>`
