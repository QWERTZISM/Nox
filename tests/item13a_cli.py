#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche A group 5: CLI depth, std/cli.nx.

Nested subcommands with aliases, per-command args/help,
required/optional/positional/variadic (nargs 1/?/*/+),
choices, defaults, labelled env fallback (source
tracking), --help/--version, usage+exit-code errors as
must-use Result (2 parse, 1007 help, 1008 version, 22
spec; never a panic on bad input), and bash/zsh/fish
completion generation from the same spec. Layered on
std/nx/argparse.nx (PyNamespace values); flat argparse
backward compatibility is exercised here and by
tests/stdlib_nx2.py.

Differential: a driver binary with a spec mirrored in
CPython argparse runs seeded argv cases (plus hand
cases) against the Python oracle for overlapping
semantics (subparsers+aliases, abbreviations, combined
shorts, --opt=value, append, choices, required,
defaults, nargs */?, -- terminator, negative numbers,
Persian/UTF-8 values). Help/version exit codes differ
by design (Python 0, Nox 1007/1008) and are compared
as classes. Completion output for a tiny spec is
snapshot-checked exactly for all three shells, bash
completion is exercised functionally, and zsh output
is syntax-checked when zsh is present (fish is not
installed here; its snapshot is still exact).
Programs run via ./nxc-self --audit-heap, 0 live.
"""
import argparse
import contextlib
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


APP = r'''
import "std/cli.nx";

function av():Vector<String> {return Vector<String>();}
function pa(v:Vector<String>,s:string):Vector<String> {
    v.push(String.from(s));
    return move v;
}
function ev():Vector<String> {return Vector<String>();}
function join_all(res:CliResult,dest:string):String {
    let all=res.get_all(dest);
    let out=String();
    let total=all.length();
    for i in range(0,total) {
        let item=all.remove(0);
        if i>0 {out.append(",");}
        out.append(item.to_string());
        all.push(move item);
    }
    return move out;
}
function field(res:CliResult,dest:string):String {
    let out=String.from(dest);
    out.append("=");
    if res.has(dest) {
        let joined=join_all(res.clone(),dest);
        out.append(joined.to_string());
    }else {
        out.append("-");
    }
    out.append(":");
    let src=res.source(dest);
    if src.length()>0 {out.append(src.to_string());}
    else {out.append("-");}
    return move out;
}
function make_tool():CliApp {
    let app=cli_app("tool","1.2.3","does things");
    let verbose=app.add_flag(0,"--verbose","-v","loud");
    let g1=app.arg_global(0,verbose,true);
    let color=app.add_flag(0,"--color","","color output");
    let g2=app.arg_global(0,color,true);
    let e1=app.arg_env(0,color,"TOOL_COLOR");
    let count=app.add_option(0,"--count","-c","int","how many");
    let d1=app.arg_default(0,count,"3");
    let e2=app.arg_env(0,count,"TOOL_COUNT");
    let tag=app.add_append(0,"--tag","","string","tags");
    let format=app.add_option(0,"--format","","string","output format");
    let d2=app.arg_default(0,format,"text");
    let e3=app.arg_env(0,format,"TOOL_FORMAT");
    let choices=Vector<string>();
    choices.push("json"); choices.push("text");
    let c1=app.arg_choices(0,format,move choices);
    let output=app.add_option(0,"--output","-o","string","output file");
    let e4=app.arg_env(0,output,"TOOL_OUTPUT");
    let ratio=app.add_option(0,"--ratio","","double","ratio");
    let d3=app.arg_default(0,ratio,"1.5");
    let verbosity=app.add_count(0,"--loudness","","more loud");
    let nocache=app.add_flag_false(0,"--no-cache","","disable cache");
    let maybe=app.add_option(0,"--maybe","","string","maybe value");
    let n1=app.arg_nargs(0,maybe,"?","const-val");
    let g3=app.arg_global(0,maybe,true);
    let items=app.add_option(0,"--items","","string","items");
    let n2=app.arg_nargs(0,items,"*","");
    let g4=app.arg_global(0,items,true);
    let e6=app.arg_env(0,items,"TOOL_ITEMS");
    let need=app.add_option(0,"--need","","string","needed values");
    let n3=app.arg_nargs(0,need,"+","");
    let g5=app.arg_global(0,need,true);
    let remote=app.add_command(0,"remote","manage remotes");
    let a1=app.add_alias(remote,"r");
    let s1=app.set_subcommand_required(0,true);
    let s2=app.set_subcommand_required(remote,true);
    let url=app.add_option(remote,"--url","","string","remote url");
    let r1=app.arg_required(remote,url,true);
    let e5=app.arg_env(remote,url,"TOOL_URL");
    let add_cmd=app.add_command(remote,"add","add a remote");
    let a2=app.add_alias(add_cmd,"a");
    let name_arg=app.add_positional(add_cmd,"name","string","remote name");
    let depth=app.add_option(add_cmd,"--depth","","int","depth");
    let d4=app.arg_default(add_cmd,depth,"1");
    let paths=app.add_variadic(add_cmd,"paths","string",false,"paths");
    let list_cmd=app.add_command(remote,"list","list remotes");
    let limit=app.add_option(list_cmd,"--limit","","int","max rows");
    let d5=app.arg_default(list_cmd,limit,"10");
    let all_flag=app.add_flag(list_cmd,"--all","","show all");
    let local_cmd=app.add_command(0,"local","local work");
    let path_arg=app.add_positional_optional(local_cmd,"path","string","path");
    let mode=app.add_option(local_cmd,"--mode","","string","mode");
    let d6=app.arg_default(local_cmd,mode,"fast");
    let modes=Vector<string>();
    modes.push("fast"); modes.push("safe");
    let c2=app.arg_choices(local_cmd,mode,move modes);
    let serve=app.add_command(0,"serve","serve it");
    let proto=app.add_positional(serve,"proto","string","protocol");
    let protos=Vector<string>();
    protos.push("http"); protos.push("https");
    let c3=app.arg_choices(serve,proto,move protos);
    return move app;
}
function spec_check(label:string,app:CliApp):void {
    let valid=app.validate_spec();
    let err_text=app.last_error();
    print(label,valid.unwrap_err(),err_text.to_string());
}
function run(label:string,argv:Vector<String>,
             env_pairs:Vector<String>):void {
    let app=make_tool();
    let result=app.parse_with_env(move argv,move env_pairs);
    if result.is_err() {
        let err_text=app.last_error();
        let has_usage=err_text.contains("usage: tool");
        print(label,"err",result.unwrap_err(),has_usage);
        return;
    }
    let res=result.take();
    let out=String.from(label);
    out.append("|ok|");
    out.append(res.command_path.to_string());
    let dests=Vector<string>();
    dests.push("verbose"); dests.push("color");
    dests.push("count"); dests.push("tag");
    dests.push("format"); dests.push("output");
    dests.push("ratio"); dests.push("loudness");
    dests.push("no_cache"); dests.push("maybe");
    dests.push("items"); dests.push("need");
    dests.push("url"); dests.push("name");
    dests.push("depth"); dests.push("paths");
    dests.push("limit"); dests.push("all");
    dests.push("path"); dests.push("mode");
    dests.push("proto");
    for i in range(0,dests.length()) {
        out.append("|");
        let f=field(res.clone(),dests.at(i));
        out.append(f.to_string());
    }
    print(out.to_string());
}
function run_err_text(label:string,argv:Vector<String>):void {
    let app=make_tool();
    let result=app.parse_with_env(move argv,ev());
    print(label,result.unwrap_err());
    let err_text=app.last_error();
    print(err_text.to_string());
}

run("root-empty",av(),ev());
run("alias-persian",pa(pa(pa(pa(pa(av(),"r"),"--url"),"u1"),"a"),"سلام"),ev());
run("persian-paths",pa(pa(pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"add"),"n1"),"مسیر/الف"),"b.txt"),ev());
run("global-before",pa(pa(pa(pa(pa(av(),"-v"),"remote"),"--url"),"u"),"list"),ev());
run("global-after",pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"-v"),ev());
run("abbrev",pa(pa(pa(pa(pa(av(),"--verb"),"remote"),"--url"),"u"),"list"),ev());
run("abbrev-ambiguous",pa(av(),"--ver"),ev());
run("version-long",pa(av(),"--version"),ev());
run("version-short",pa(av(),"-V"),ev());
run("version-sub",pa(pa(av(),"remote"),"--version"),ev());
run("help-root",pa(av(),"-h"),ev());
run("help-remote",pa(pa(av(),"remote"),"--help"),ev());
run("help-cmd",pa(av(),"help"),ev());
run("help-cmd-deep",pa(pa(pa(av(),"help"),"remote"),"add"),ev());
run("help-cmd-bogus",pa(pa(av(),"help"),"bogus"),ev());
run("bogus-cmd",pa(av(),"bogus"),ev());
run("remote-no-sub",pa(pa(pa(av(),"remote"),"--url"),"u"),ev());
run("add-missing",pa(pa(av(),"remote"),"add"),ev());
run("count-limit",pa(pa(pa(pa(pa(pa(av(),"--count=7"),"remote"),"--url"),"u"),"list"),"--limit"),ev());
run("count-limit2",pa(pa(pa(pa(pa(pa(pa(av(),"--count=7"),"remote"),"--url"),"u"),"list"),"--limit"),"5"),ev());
run("count-bad",pa(pa(av(),"--count"),"xyz"),ev());
run("format-bad",pa(pa(av(),"--format"),"xml"),ev());
run("format-eq",pa(pa(pa(pa(pa(av(),"--format=json"),"remote"),"--url"),"u"),"list"),ev());
run("short-value",pa(pa(pa(pa(pa(av(),"-c7"),"remote"),"--url"),"u"),"list"),ev());
run("short-combined",pa(pa(pa(pa(pa(av(),"-vc7"),"remote"),"--url"),"u"),"list"),ev());
run("short-eq",pa(pa(pa(pa(pa(av(),"-c=7"),"remote"),"--url"),"u"),"list"),ev());
run("short-unknown",pa(av(),"-vqx"),ev());
run("append",pa(pa(pa(pa(pa(pa(pa(av(),"--tag"),"الف"),"--tag=b"),"remote"),"--url"),"u"),"list"),ev());
run("maybe-empty-eq",pa(pa(pa(pa(pa(av(),"--maybe="),"remote"),"--url"),"u"),"list"),ev());
run("maybe-leaf",pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--maybe"),ev());
run("maybe-value",pa(pa(pa(pa(pa(pa(av(),"--maybe"),"val"),"remote"),"--url"),"u"),"list"),ev());
run("items-greedy",pa(pa(pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--items"),"a"),"b"),ev());
run("items-stop",pa(pa(pa(pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--items"),"a"),"b"),"--all"),ev());
run("items-overwrite",pa(pa(pa(pa(pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--items"),"a"),"--items"),"b"),"c"),ev());
run("need-none",pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--need"),ev());
run("need-values",pa(pa(pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--need"),"x"),"y"),ev());
run("local-empty",pa(av(),"local"),ev());
run("local-persian",pa(pa(av(),"local"),"سلام.txt"),ev());
run("local-terminator",pa(pa(pa(av(),"local"),"--"),"--weird"),ev());
run("local-negative",pa(pa(av(),"local"),"-1"),ev());
run("local-mode-bad",pa(pa(pa(av(),"local"),"--mode"),"slow"),ev());
run("serve-choice",pa(pa(av(),"serve"),"https"),ev());
run("serve-bad",pa(pa(av(),"serve"),"ftp"),ev());
run("env-count",pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),pa(ev(),"TOOL_COUNT=9"));
run("env-beaten",pa(pa(pa(pa(pa(pa(av(),"--count"),"4"),"remote"),"--url"),"u"),"list"),pa(ev(),"TOOL_COUNT=9"));
run("env-format-bad",pa(av(),"local"),pa(ev(),"TOOL_FORMAT=xml"));
run("env-url-required",pa(pa(av(),"remote"),"list"),pa(ev(),"TOOL_URL=env-url"));
run("env-color",pa(av(),"local"),pa(ev(),"TOOL_COLOR=yes"));
run("env-color-bad",pa(av(),"local"),pa(ev(),"TOOL_COLOR=maybe"));
run("env-output-persian",pa(av(),"local"),pa(ev(),"TOOL_OUTPUT=سلام.txt"));
run("env-items-split",pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),pa(ev(),"TOOL_ITEMS=a,ب,c"));
run("unknown-option",pa(av(),"--bogus"),ev());
run("flag-inline",pa(av(),"--verbose=true"),ev());
run("count-missing-value",pa(av(),"--count"),ev());
run("count-option-next",pa(pa(av(),"--count"),"--verbose"),ev());
run("count-action",pa(pa(pa(pa(pa(pa(av(),"--loudness"),"--loudness"),"remote"),"--url"),"u"),"list"),ev());
run("flag-false",pa(pa(av(),"--no-cache"),"local"),ev());
run("ratio",pa(pa(pa(pa(pa(av(),"--ratio=2.5"),"remote"),"--url"),"u"),"list"),ev());
run("ratio-bad",pa(pa(av(),"--ratio"),"abc"),ev());
run("parent-opt-after-sub",pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"--count"),ev());
run("unknown-before-help",pa(pa(av(),"--bogus"),"-h"),ev());
run("unknown-deferred",pa(pa(av(),"--bogus"),"local"),ev());
run("required-beats-unknown",pa(av(),"--bogus"),ev());
run("extra-positional",pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"stray"),ev());

// parse_known: unknowns land in extras, required still enforced.
let known_app=make_tool();
let known_argv=pa(pa(pa(pa(pa(av(),"--bogus"),"remote"),"--url"),"u"),"list");
let known_result=known_app.parse_known_with_env(move known_argv,ev());
let known_res=known_result.take();
let known_extras=known_res.extras.length();
let known_first=known_res.extras.remove(0);
print("known",known_extras,known_first.to_string(),
      known_res.command_path.to_string());
let known2_app=make_tool();
let known2_argv=pa(pa(pa(pa(pa(av(),"remote"),"--url"),"u"),"list"),"stray");
let known2_result=known2_app.parse_known_with_env(move known2_argv,ev());
let known2_res=known2_result.take();
let known2_extras=known2_res.extras.length();
let known2_first=known2_res.extras.remove(0);
print("known2",known2_extras,known2_first.to_string());

// Exact error/help/version text blocks.
run_err_text("err-bogus",pa(av(),"bogus"));
run_err_text("err-missing",pa(pa(av(),"remote"),"add"));
run_err_text("err-choice",pa(pa(av(),"--format"),"xml"));
run_err_text("help-remote-text",pa(pa(av(),"remote"),"--help"));
run_err_text("help-add-text",pa(pa(pa(av(),"help"),"remote"),"add"));
run_err_text("version-text",pa(av(),"--version"));

// Spec validation: err 22, never a panic.
let dup_cmd=cli_app("t","","d");
let dc1=dup_cmd.add_command(0,"go","one");
let dc2=dup_cmd.add_command(0,"go","two");
spec_check("spec-dup-cmd",move dup_cmd);
let dup_alias=cli_app("t","","d");
let da1=dup_alias.add_command(0,"go","one");
let da2=dup_alias.add_command(0,"stop","two");
let da3=dup_alias.add_alias(da2,"go");
spec_check("spec-dup-alias",move dup_alias);
let dup_opt=cli_app("t","","d");
let do1=dup_opt.add_flag(0,"--loud","-l","one");
let do2=dup_opt.add_flag(0,"--loud","-x","two");
spec_check("spec-dup-opt",move dup_opt);
let bad_nargs=cli_app("t","","d");
let bn1=bad_nargs.add_option(0,"--num","","int","n");
let bn2=bad_nargs.arg_nargs(0,bn1,"2","");
spec_check("spec-bad-nargs",move bad_nargs);
let after_var=cli_app("t","","d");
let av1=after_var.add_variadic(0,"rest","string",false,"r");
let av2=after_var.add_positional(0,"tail","string","t");
spec_check("spec-after-variadic",move after_var);
let bad_env=cli_app("t","","d");
let be1=bad_env.add_option(0,"--num","","int","n");
let be2=bad_env.arg_env(0,be1,"9BAD-NAME");
spec_check("spec-bad-env",move bad_env);
let bad_parent_app=cli_app("t","","d");
print("spec-bad-parent",bad_parent_app.add_command(99,"go","x"),
      bad_parent_app.add_flag(99,"--x","","x"),
      bad_parent_app.arg_required(0,99,true));
let shell_app=make_tool();
let shell_result=shell_app.completion("tcsh");
print("spec-bad-shell",shell_result.unwrap_err());
let shell_err=shell_app.last_error();
print(shell_err.to_string());

// Clone independence.
let orig=make_tool();
let cloned=orig.clone();
let clone_argv=pa(av(),"local");
let clone_result=cloned.parse_with_env(move clone_argv,ev());
print("clone",clone_result.is_ok(),orig.command_count(),
      cloned.command_count());

// Real-environment parse() (TOOL_FORMAT set by harness).
let env_app=cli_app("envtool","","env demo");
let env_format=env_app.add_option(0,"--format","","string","fmt");
let env_d=env_app.arg_default(0,env_format,"text");
let env_e=env_app.arg_env(0,env_format,"TOOL_FORMAT");
let env_result=env_app.parse(av());
let env_res=env_result.take();
let env_value=env_res.get_string_or("format","?");
let env_source=env_res.source("format");
print("real-env",env_value.to_string(),env_source.to_string());

// Flat argparse backward compatibility.
let flat=argparse_parser("tool","does things");
flat.add_argument_typed("--count","int",false,"3","how many");
flat.add_flag("--verbose","-v","loud");
flat.add_append("--tag","tags");
flat.add_positional("input","string","input file");
let flat_argv=pa(pa(pa(pa(av(),"-v"),"--count=7"),"--tag"),"a");
let flat_argv2=pa(pa(move flat_argv,"--tag=b"),"in.txt");
let flat_result=flat.parse_args(move flat_argv2);
let flat_ns=flat_result.take();
let flat_count=flat_ns.get_int("count");
let flat_tags=flat_ns.get_all("tag");
let flat_input=flat_ns.get_string_or("input","");
print("flat",flat_count.unwrap(),flat_ns.get_bool("verbose"),
      flat_tags.length(),flat_input.to_string());
let removed=flat_ns.remove_value("tag");
print("flat-remove",removed,flat_ns.has("tag"));
flat_ns.clear();
print("flat-clear",flat_ns.has("count"));
'''

DRIVER = r'''
import "std/cli.nx";
let app=cli_app("tool","1.2.3","does things");
let verbose=app.add_flag(0,"--verbose","-v","loud");
let count=app.add_option(0,"--count","-c","int","how many");
let d1=app.arg_default(0,count,"3");
let tag=app.add_append(0,"--tag","","string","tags");
let format=app.add_option(0,"--format","","string","output format");
let d2=app.arg_default(0,format,"text");
let choices=Vector<string>();
choices.push("json"); choices.push("text");
let c1=app.arg_choices(0,format,move choices);
let remote=app.add_command(0,"remote","manage remotes");
let a1=app.add_alias(remote,"r");
let s1=app.set_subcommand_required(0,true);
let s2=app.set_subcommand_required(remote,true);
let url=app.add_option(remote,"--url","","string","remote url");
let r1=app.arg_required(remote,url,true);
let add_cmd=app.add_command(remote,"add","add a remote");
let a2=app.add_alias(add_cmd,"a");
let name_arg=app.add_positional(add_cmd,"name","string","remote name");
let depth=app.add_option(add_cmd,"--depth","","int","depth");
let d3=app.arg_default(add_cmd,depth,"1");
let paths=app.add_variadic(add_cmd,"paths","string",false,"paths");
let list_cmd=app.add_command(remote,"list","list remotes");
let limit=app.add_option(list_cmd,"--limit","","int","max rows");
let d4=app.arg_default(list_cmd,limit,"10");
let all_flag=app.add_flag(list_cmd,"--all","","show all");
let local_cmd=app.add_command(0,"local","local work");
let path_arg=app.add_positional_optional(local_cmd,"path","string","path");
let mode=app.add_option(local_cmd,"--mode","","string","mode");
let d5=app.arg_default(local_cmd,mode,"fast");
let modes=Vector<string>();
modes.push("fast"); modes.push("safe");
let c2=app.arg_choices(local_cmd,mode,move modes);
let result=app.parse_with_env(cli_argv(),Vector<String>());
if result.is_err() {
    print("err",result.unwrap_err());
} else {
    let res=result.take();
    let out=String.from("ok|");
    out.append(res.command_path.to_string());
    let dests=Vector<string>();
    dests.push("verbose"); dests.push("count");
    dests.push("tag"); dests.push("format");
    dests.push("url"); dests.push("name");
    dests.push("depth"); dests.push("paths");
    dests.push("limit"); dests.push("all");
    dests.push("path"); dests.push("mode");
    for i in range(0,dests.length()) {
        out.append("|");
        out.append(dests.at(i));
        out.append("=");
        if res.has(dests.at(i)) {
            let all=res.get_all(dests.at(i));
            let total=all.length();
            if total==0 {out.append("-");}
            for j in range(0,total) {
                let item=all.remove(0);
                if j>0 {out.append(",");}
                out.append(item.to_string());
                all.push(move item);
            }
        } else {
            out.append("-");
        }
    }
    print(out.to_string());
}
'''

TINY = r'''
import "std/cli.nx";
let app=cli_app("tiny","0.1","tiny tool");
let verbose=app.add_flag(0,"--verbose","-v","loud");
let g1=app.arg_global(0,verbose,true);
let format=app.add_option(0,"--format","","string","output format");
let d1=app.arg_default(0,format,"text");
let choices=Vector<string>();
choices.push("json"); choices.push("text");
let c1=app.arg_choices(0,format,move choices);
let remote=app.add_command(0,"remote","manage remotes");
let a1=app.add_alias(remote,"r");
let add_cmd=app.add_command(remote,"add","add one");
let name_arg=app.add_positional(add_cmd,"name","string","name");
let list_cmd=app.add_command(remote,"list","list all");
let limit=app.add_option(list_cmd,"--limit","","int","max rows");
print("===bash===");
let bash_text=app.completion_bash();
print(bash_text.to_string());
print("===zsh===");
let zsh_text=app.completion_zsh();
print(zsh_text.to_string());
print("===fish===");
let fish_text=app.completion_fish();
print(fish_text.to_string());
'''

REJECT = """
import "std/cli.nx";
let app=cli_app("tool","1","d");
let argv=Vector<String>();
app.parse(move argv);
"""


def build(src_text, src_name, exe):
    src = ROOT / src_name
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        if Path(exe).exists():
            Path(exe).unlink()
        return subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
    finally:
        src.unlink(missing_ok=True)


def run_exe(exe, args=(), extra_env=None):
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("TOOL_"):
            del env[key]
    if extra_env:
        env.update(extra_env)
    return subprocess.run([str(exe), *args], capture_output=True,
                          text=True, timeout=60, cwd=ROOT, env=env)

DESTS = ["verbose", "count", "tag", "format", "url", "name",
         "depth", "paths", "limit", "all", "path", "mode"]


def python_oracle(argv):
    """CPython argparse mirror of DRIVER; returns the
    canonical line the Nox driver prints, with help and
    version mapped to the Nox err classes."""
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--count", "-c", type=int, default=3)
    parser.add_argument("--tag", action="append")
    parser.add_argument("--format", choices=["json", "text"],
                        default="text")
    parser.add_argument("--version", "-V", action="version",
                        version="tool 1.2.3")
    subs = parser.add_subparsers(dest="command", required=True)
    remote = subs.add_parser("remote", aliases=["r"])
    remote.add_argument("--url", required=True)
    rsubs = remote.add_subparsers(dest="remote_command",
                                  required=True)
    add = rsubs.add_parser("add", aliases=["a"])
    add.add_argument("name")
    add.add_argument("--depth", type=int, default=1)
    add.add_argument("paths", nargs="*")
    lst = rsubs.add_parser("list")
    lst.add_argument("--limit", type=int, default=10)
    lst.add_argument("--all", action="store_true")
    local = subs.add_parser("local")
    local.add_argument("path", nargs="?")
    local.add_argument("--mode", choices=["fast", "safe"],
                       default="fast")
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            ns = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 0:
            # help or version: first such token wins
            for a in argv:
                if a == "--":
                    break
                if a in ("-V", "--version") or \
                        (a.startswith("--vers")
                         and len(a) > 6):
                    return "err 1008"
                if a in ("-h", "--help") or \
                        (a.startswith("--hel")
                         and len(a) > 5):
                    return "err 1007"
            return "err 1007"
        return f"err {exc.code}"
    cmd = ns.command
    if cmd == "r":
        cmd = "remote"
    path = cmd
    if cmd == "remote":
        sub = ns.remote_command
        if sub == "a":
            sub = "add"
        path = f"remote {sub}"
    parts = [f"ok|{path}"]
    for dest in DESTS:
        value = getattr(ns, dest, None)
        if value is None or value == []:
            text = "-"
        elif isinstance(value, list):
            text = ",".join(str(v) for v in value)
        elif isinstance(value, bool):
            text = "true" if value else "false"
        else:
            text = str(value)
        parts.append(f"{dest}={text}")
    return "|".join(parts)


HAND_CASES = [
    [], ["remote", "--url", "u", "list"],
    ["r", "--url", "u", "a", "سلام", "p1", "مسیر"],
    ["-v", "remote", "--url=u", "list", "--all"],
    ["--verb", "local"], ["--ver", "local"],
    ["--version"], ["-V"], ["-h"], ["remote", "--help"],
    ["--count", "-1", "local"], ["local", "-1"],
    ["remote", "--url", "u", "add", "--", "-x"],
    ["local", "--", "--mode"],
    ["-vc7", "local"], ["-c=7", "local"], ["-vqx"],
    ["--tag", "a", "--tag=b", "local"],
    ["--format", "xml", "local"], ["--count", "xyz", "local"],
    ["remote", "list"], ["remote", "--url", "u"],
    ["bogus"], ["local", "a", "b"],
    ["remote", "--url", "u", "add", "n", "p", "--depth", "2"],
    ["local", "--mode", "safe", "x"],
    ["--count"], ["--count", "--verbose", "local"],
    ["remote", "--url", "u", "list", "--limit=5"],
]

POOL = ["remote", "r", "local", "add", "a", "list",
        "--verbose", "-v", "--count", "3", "--count=7",
        "--count=xyz", "-c7", "-vc7", "--tag", "t1",
        "--format", "json", "--format=xml", "--url", "u",
        "--depth", "2", "--limit", "5", "--all",
        "--mode", "fast", "--mode=slow", "name1", "p1",
        "--", "-h", "--help", "--version", "-V",
        "--verb", "--bogus", "-x", "-1", "سلام"]


def seeded_cases(count=400):
    rng = random.Random(20261228)
    cases = list(HAND_CASES)
    for _ in range(count):
        n = rng.randrange(0, 7)
        cases.append([rng.choice(POOL) for _ in range(n)])
    return cases

EXPECTED = "root-empty err 2 true\nalias-persian|ok|remote add|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u1:argv|name=سلام:argv|depth=1:default|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=-:-|proto=-:-\npersian-paths|ok|remote add|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=n1:argv|depth=1:default|paths=مسیر/الف,b.txt:argv|limit=-:-|all=-:-|path=-:-|mode=-:-|proto=-:-\nglobal-before|ok|remote list|verbose=true:argv|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nglobal-after|ok|remote list|verbose=true:argv|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nabbrev|ok|remote list|verbose=true:argv|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nabbrev-ambiguous err 2 true\nversion-long err 1008 false\nversion-short err 1008 false\nversion-sub err 2 true\nhelp-root err 1007 true\nhelp-remote err 1007 true\nhelp-cmd err 1007 true\nhelp-cmd-deep err 1007 true\nhelp-cmd-bogus err 2 true\nbogus-cmd err 2 true\nremote-no-sub err 2 true\nadd-missing err 2 true\ncount-limit err 2 true\ncount-limit2|ok|remote list|verbose=false:default|color=false:default|count=7:argv|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=5:argv|all=false:default|path=-:-|mode=-:-|proto=-:-\ncount-bad err 2 true\nformat-bad err 2 true\nformat-eq|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=json:argv|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nshort-value|ok|remote list|verbose=false:default|color=false:default|count=7:argv|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nshort-combined|ok|remote list|verbose=true:argv|color=false:default|count=7:argv|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nshort-eq|ok|remote list|verbose=false:default|color=false:default|count=7:argv|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nshort-unknown err 2 true\nappend|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=الف,b:argv|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nmaybe-empty-eq|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=:argv|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nmaybe-leaf|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=const-val:argv|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nmaybe-value|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=val:argv|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nitems-greedy|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=a,b:argv|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nitems-stop|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=a,b:argv|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=true:argv|path=-:-|mode=-:-|proto=-:-\nitems-overwrite|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=b,c:argv|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nneed-none err 2 true\nneed-values|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=x,y:argv|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nlocal-empty|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=fast:default|proto=-:-\nlocal-persian|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=سلام.txt:argv|mode=fast:default|proto=-:-\nlocal-terminator|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=--weird:argv|mode=fast:default|proto=-:-\nlocal-negative|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-1:argv|mode=fast:default|proto=-:-\nlocal-mode-bad err 2 true\nserve-choice|ok|serve|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=-:-|proto=https:argv\nserve-bad err 2 true\nenv-count|ok|remote list|verbose=false:default|color=false:default|count=9:env:TOOL_COUNT|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nenv-beaten|ok|remote list|verbose=false:default|color=false:default|count=4:argv|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nenv-format-bad err 2 true\nenv-url-required|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=env-url:env:TOOL_URL|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nenv-color|ok|local|verbose=false:default|color=true:env:TOOL_COLOR|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=fast:default|proto=-:-\nenv-color-bad err 2 true\nenv-output-persian|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=سلام.txt:env:TOOL_OUTPUT|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=fast:default|proto=-:-\nenv-items-split|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=true:default|maybe=-:-|items=a,ب,c:env:TOOL_ITEMS|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nunknown-option err 2 true\nflag-inline err 2 true\ncount-missing-value err 2 true\ncount-option-next err 2 true\ncount-action|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=2:argv|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nflag-false|ok|local|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=1.5:default|loudness=0:default|no_cache=false:argv|maybe=-:-|items=-:-|need=-:-|url=-:-|name=-:-|depth=-:-|paths=-:-|limit=-:-|all=-:-|path=-:-|mode=fast:default|proto=-:-\nratio|ok|remote list|verbose=false:default|color=false:default|count=3:default|tag=-:-|format=text:default|output=-:-|ratio=2.5:argv|loudness=0:default|no_cache=true:default|maybe=-:-|items=-:-|need=-:-|url=u:argv|name=-:-|depth=-:-|paths=-:-|limit=10:default|all=false:default|path=-:-|mode=-:-|proto=-:-\nratio-bad err 2 true\nparent-opt-after-sub err 2 true\nunknown-before-help err 1007 true\nunknown-deferred err 2 true\nrequired-beats-unknown err 2 true\nextra-positional err 2 true\nknown 1 --bogus remote list\nknown2 1 stray\nerr-bogus 2\nusage: tool [-h] [-V] [--verbose] [--color] [--count COUNT] [--tag TAG] [--format FORMAT] [--output OUTPUT] [--ratio RATIO] [--loudness] [--no-cache] [--maybe MAYBE?] [--items ITEMS ...] [--need NEED [NEED ...]] {remote,local,serve} ...\ntool: error: argument command: invalid choice: 'bogus' (choose from 'remote', 'r', 'local', 'serve')\n\nerr-missing 2\nusage: tool remote add [-h] [--verbose] [--color] [--maybe MAYBE?] [--items ITEMS ...] [--need NEED [NEED ...]] [--depth DEPTH] name [paths ...]\ntool remote add: error: the following arguments are required: --url, name\n\nerr-choice 2\nusage: tool [-h] [-V] [--verbose] [--color] [--count COUNT] [--tag TAG] [--format FORMAT] [--output OUTPUT] [--ratio RATIO] [--loudness] [--no-cache] [--maybe MAYBE?] [--items ITEMS ...] [--need NEED [NEED ...]] {remote,local,serve} ...\ntool: error: argument --format: invalid choice: 'xml' (choose from 'json', 'text')\n\nhelp-remote-text 1007\nusage: tool remote [-h] [--verbose] [--color] [--maybe MAYBE?] [--items ITEMS ...] [--need NEED [NEED ...]] [--url URL] {add,list} ...\n\nmanage remotes\n\ncommands:\n  add (a)  add a remote\n  list  list remotes\n\noptions:\n  -h, --help  show this help message and exit\n  -v, --verbose  loud\n  --color  color output [env: TOOL_COLOR]\n  --maybe MAYBE  maybe value\n  --items ITEMS  items [env: TOOL_ITEMS]\n  --need NEED  needed values\n  --url URL  remote url [env: TOOL_URL] (required)\n\nhelp-add-text 1007\nusage: tool remote add [-h] [--verbose] [--color] [--maybe MAYBE?] [--items ITEMS ...] [--need NEED [NEED ...]] [--depth DEPTH] name [paths ...]\n\nadd a remote\n\npositional arguments:\n  name  remote name\n  paths  paths\n\noptions:\n  -h, --help  show this help message and exit\n  -v, --verbose  loud\n  --color  color output [env: TOOL_COLOR]\n  --maybe MAYBE  maybe value\n  --items ITEMS  items [env: TOOL_ITEMS]\n  --need NEED  needed values\n  --depth DEPTH  depth [default: 1]\n\nversion-text 1008\ntool 1.2.3\n\nspec-dup-cmd 22 cli spec error: duplicate command 'go'\n\nspec-dup-alias 22 cli spec error: alias collides with command 'go'\n\nspec-dup-opt 22 cli spec error: duplicate argument '--loud'\n\nspec-bad-nargs 22 cli spec error: bad nargs '2' for '--num'\n\nspec-after-variadic 22 cli spec error: positional after variadic: 'tail'\n\nspec-bad-env 22 cli spec error: bad env var '9BAD-NAME'\n\nspec-bad-parent -1 -1 false\nspec-bad-shell 22\ncli spec error: unknown shell 'tcsh' (choose from 'bash', 'zsh', 'fish')\n\nclone true 6 6\nreal-env json env:TOOL_FORMAT\nflat 7 true 2 in.txt\nflat-remove 2 false\nflat-clear false\n"
BASH_SNAPSHOT = '# bash completion for tiny (generated by std/cli.nx; do not edit)\n_tiny() {\n    local cur prev cmd i\n    cur="${COMP_WORDS[COMP_CWORD]}"\n    prev=""\n    if (( COMP_CWORD > 0 )); then prev="${COMP_WORDS[COMP_CWORD-1]}"; fi\n    cmd=""\n    for ((i=1; i<COMP_CWORD; i++)); do\n        case "$cmd:${COMP_WORDS[i]}" in\n            \':remote\'|\':r\') cmd=\'remote\' ;;\n            \'remote:add\') cmd=\'remote add\' ;;\n            \'remote:list\') cmd=\'remote list\' ;;\n        esac\n    done\n    case "$prev" in\n        --format) COMPREPLY=( $(compgen -W \'json text\' -- "$cur") ); return ;;\n        --limit) COMPREPLY=( $(compgen -f -- "$cur") ); return ;;\n    esac\n    case "$cmd" in\n        \'\') COMPREPLY=( $(compgen -W \'-h --help -V --version -v --verbose --format remote r\' -- "$cur") ) ;;\n        \'remote\') COMPREPLY=( $(compgen -W \'-h --help -v --verbose add list\' -- "$cur") ) ;;\n        \'remote add\') COMPREPLY=( $(compgen -W \'-h --help -v --verbose\' -- "$cur") ) ;;\n        \'remote list\') COMPREPLY=( $(compgen -W \'-h --help -v --verbose --limit\' -- "$cur") ) ;;\n    esac\n}\ncomplete -F _tiny \'tiny\'\n'
ZSH_SNAPSHOT = '#compdef tiny\n# zsh completion for tiny (generated by std/cli.nx; do not edit)\n_tiny() {\n    local cmd="" i\n    local -a candidates\n    for ((i=2; i<CURRENT; i++)); do\n        case "$cmd:${words[i]}" in\n            \':remote\'|\':r\') cmd=\'remote\' ;;\n            \'remote:add\') cmd=\'remote add\' ;;\n            \'remote:list\') cmd=\'remote list\' ;;\n        esac\n    done\n    case "${words[CURRENT-1]}" in\n        --format) compadd -- \'json\' \'text\'; return ;;\n        --limit) _files; return ;;\n    esac\n    case "$cmd" in\n        \'\') candidates=(\n            \'remote:manage remotes\'\n            \'r:manage remotes\'\n            \'-h:show this help message and exit\'\n            \'--help:show this help message and exit\'\n            \'-V:show version and exit\'\n            \'--version:show version and exit\'\n            \'-v:loud\'\n            \'--verbose:loud\'\n            \'--format:output format\'\n        ) ;;\n        \'remote\') candidates=(\n            \'add:add one\'\n            \'list:list all\'\n            \'-h:show this help message and exit\'\n            \'--help:show this help message and exit\'\n            \'-v:loud\'\n            \'--verbose:loud\'\n        ) ;;\n        \'remote add\') candidates=(\n            \'-h:show this help message and exit\'\n            \'--help:show this help message and exit\'\n            \'-v:loud\'\n            \'--verbose:loud\'\n        ) ;;\n        \'remote list\') candidates=(\n            \'-h:show this help message and exit\'\n            \'--help:show this help message and exit\'\n            \'-v:loud\'\n            \'--verbose:loud\'\n            \'--limit:max rows\'\n        ) ;;\n    esac\n    _describe \'tiny\' candidates\n}\n'
FISH_SNAPSHOT = '# fish completion for tiny (generated by std/cli.nx; do not edit)\n# Path condition matches the non-option\n# tokens typed so far; positional values\n# therefore also count (approximation).\nfunction __tiny_path_is\n    set -l want $argv\n    set -l seen\n    for tok in (commandline -opc)[2..-1]\n        if not string match -q -- \'-*\' $tok\n            set seen $seen $tok\n        end\n    end\n    test "$seen" = "$want"\nend\ncomplete -c \'tiny\' -f\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -a \'remote\' -d \'manage remotes\'\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -a \'r\' -d \'manage remotes\'\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -s h -l help -d \'show this help message and exit\'\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -s V -l version -d \'show version and exit\'\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -s v -l verbose -d \'loud\'\ncomplete -c \'tiny\' -n \'__tiny_path_is\' -l format -xa \'json text\' -d \'output format\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote\' -a \'add\' -d \'add one\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote\' -a \'list\' -d \'list all\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote\' -s h -l help -d \'show this help message and exit\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote\' -s v -l verbose -d \'loud\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote add\' -s h -l help -d \'show this help message and exit\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote add\' -s v -l verbose -d \'loud\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote list\' -s h -l help -d \'show this help message and exit\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote list\' -s v -l verbose -d \'loud\'\ncomplete -c \'tiny\' -n \'__tiny_path_is remote list\' -l limit -r -d \'max rows\'\n'


def main():
    module = ROOT / "std" / "cli.nx"
    lines = len(module.read_text().splitlines())
    print(f"std/cli.nx {lines} lines")
    check("module present", lines > 500, f"{lines} lines")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "cliapp"
        r = build(APP, ".item13a-cli.nx", exe)
        check("cli build", r.returncode == 0,
              (r.stdout + r.stderr)[:2000])
        if r.returncode == 0:
            q = run_exe(exe, extra_env={"TOOL_FORMAT": "json"})
            check("cli rc", q.returncode == 0, q.stderr[-500:])
            check("cli heap", "0 live blocks" in q.stderr,
                  q.stderr[-300:])
            if EXPECTED:
                check("cli exact stdout", q.stdout == EXPECTED,
                      f"got:\n{q.stdout}\nwant:\n{EXPECTED}")
            else:
                print("===APP STDOUT===")
                print(q.stdout)
                print("===END APP STDOUT===")
        driver = tmp / "clidriver"
        r = build(DRIVER, ".item13a-driver.nx", driver)
        check("driver build", r.returncode == 0,
              (r.stdout + r.stderr)[:2000])
        if r.returncode == 0:
            cases = seeded_cases()
            mismatches = []
            for argv in cases:
                q = run_exe(driver, argv)
                got = q.stdout.strip()
                want = python_oracle(argv)
                if q.returncode != 0 or got != want:
                    mismatches.append(
                        f"{argv}: Nox={got!r} rc={q.returncode} "
                        f"py={want!r}")
                if "0 live blocks" not in q.stderr:
                    mismatches.append(f"{argv}: heap {q.stderr[-200:]}")
            check(f"differential vs python argparse "
                  f"({len(cases)} cases)",
                  not mismatches,
                  "\n".join(mismatches[:15]))
            print(f"differential cases {len(cases)} "
                  f"mismatches {len(mismatches)}")
        tiny = tmp / "tinyapp"
        r = build(TINY, ".item13a-tiny.nx", tiny)
        check("tiny build", r.returncode == 0,
              (r.stdout + r.stderr)[:2000])
        if r.returncode == 0:
            q = run_exe(tiny)
            check("tiny heap", "0 live blocks" in q.stderr,
                  q.stderr[-300:])
            sections = {}
            current = None
            for line in q.stdout.splitlines(keepends=True):
                marker = line.strip()
                if marker in ("===bash===", "===zsh===",
                              "===fish==="):
                    current = marker.strip("=")
                    sections[current] = ""
                elif current:
                    sections[current] += line
            # print() adds one newline after each script,
            # which itself ends with a newline.
            for shell in sections:
                if sections[shell].endswith("\n\n"):
                    sections[shell] = sections[shell][:-1]
            snapshots = {"bash": BASH_SNAPSHOT,
                         "zsh": ZSH_SNAPSHOT,
                         "fish": FISH_SNAPSHOT}
            for shell, want in snapshots.items():
                if want:
                    check(f"{shell} completion snapshot",
                          sections.get(shell) == want,
                          f"got:\n{sections.get(shell)}\n"
                          f"want:\n{want}")
                else:
                    print(f"===SNAPSHOT {shell}===")
                    print(sections.get(shell, ""))
                    print(f"===END SNAPSHOT {shell}===")
            bash_file = tmp / "tiny.bash"
            bash_file.write_text(sections.get("bash", ""))
            syn = subprocess.run(["bash", "-n", str(bash_file)],
                                 capture_output=True, text=True)
            check("bash completion syntax", syn.returncode == 0,
                  syn.stderr[:500])
            for words, want in [
                    (["tiny", ""], {"remote", "r", "--verbose",
                                    "--format", "-h", "--help",
                                    "-V", "--version", "-v"}),
                    (["tiny", "remote", ""], {"add", "list"}),
                    (["tiny", "r", ""], {"add", "list"}),
                    (["tiny", "--format", ""], {"json", "text"}),
                    (["tiny", "remote", "list", "--"],
                     {"--limit", "--verbose"}),
            ]:
                script = (
                    f"source {bash_file}\n"
                    f"COMP_WORDS=({' '.join(repr(w) for w in words)})\n"
                    f"COMP_CWORD={len(words) - 1}\n"
                    "_tiny\n"
                    "printf '%s\\n' \"${COMPREPLY[@]}\"\n")
                got = subprocess.run(["bash", "-c", script],
                                     capture_output=True,
                                     text=True)
                candidates = set(got.stdout.split())
                check(f"bash completion {words}",
                      want <= candidates,
                      f"got {sorted(candidates)} "
                      f"err {got.stderr[:300]}")
            zsh = shutil.which("zsh")
            if zsh:
                zsh_file = tmp / "_tiny"
                zsh_file.write_text(sections.get("zsh", ""))
                syn = subprocess.run([zsh, "-n", str(zsh_file)],
                                     capture_output=True,
                                     text=True)
                check("zsh completion syntax",
                      syn.returncode == 0, syn.stderr[:500])
            else:
                print("SKIP zsh syntax (zsh not installed)")
            fish = shutil.which("fish")
            if fish:
                fish_file = tmp / "tiny.fish"
                fish_file.write_text(sections.get("fish", ""))
                syn = subprocess.run(
                    [fish, "--no-execute", str(fish_file)],
                    capture_output=True, text=True)
                check("fish completion syntax",
                      syn.returncode == 0, syn.stderr[:500])
            else:
                print("SKIP fish syntax (fish not installed); "
                      "snapshot still exact")
        reject_exe = tmp / "rejectapp"
        r = build(REJECT, ".item13a-reject.nx", reject_exe)
        check("must-use Result enforced",
              r.returncode != 0
              and "Result must be used" in (r.stdout + r.stderr),
              f"rc={r.returncode} "
              f"out={(r.stdout + r.stderr)[:300]!r}")
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "item13a_cli checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "item13a_cli checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
