# SPDX-License-Identifier: MIT
"""Isolated module builds and verified reuse of separate link results."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def ordered(tasks, run):
    """Return values and raise failures in graph order, never completion order."""
    try:
        jobs = int(os.getenv("NIX_DEF_JOBS", "0"))
    except ValueError:
        jobs = 0
    jobs = min(len(tasks), 8, jobs if jobs > 0 else (os.cpu_count() or 1))
    if jobs < 2:
        return list(map(run, tasks))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(run, tasks))


def interface(store, scanner, scanner_hash, path, name, rebuild):
    inputs = [scanner_hash, name, hashlib.sha256(path.read_bytes()).hexdigest()]
    if not rebuild:
        payload = store.get("interface", inputs)
        if payload is not None:
            return payload.decode(), ""
    result = subprocess.run([scanner,path,"--interface"],capture_output=True,text=True)
    if result.returncode:
        raise ValueError(f"{name} cannot extract separate module interface")
    if not result.stderr:
        store.put("interface", inputs, result.stdout.encode())
    return result.stdout, result.stderr


def compile_unit(task, nodes, driver, arch, flags, std, std_root):
    name, folder, obj = task
    node = nodes[name]
    # No worker ever sees another unit's implementation. Imports resolve
    # against exactly the same immutable interface snapshot for all jobs.
    for child, record in nodes.items():
        dest = folder/child
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(record["source" if child == name else "stub"])
    if node["uses_std"]:
        for path, data in std.items():
            dest = folder/"std"/path.relative_to(std_root)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
    cmd = [driver,"obj" if node["app"] else "lib",name,"--separate",
           "--unit-layout","--target",arch,*flags,"-o",obj]
    return subprocess.run(cmd,cwd=folder,capture_output=True,text=True)


def identity(path):
    # Same trusted toolchain assumption as nx compile. Include ctime
    # so that restoring an mtime cannot hide an in-place replacement.
    path = Path(path)
    s = path.stat()
    return [str(path.resolve()),s.st_dev,s.st_ino,s.st_size,
            s.st_mtime_ns,s.st_ctime_ns,s.st_mode]


def link_tools(archive):
    if archive:
        names = ["ar"]
    else:
        if not sys.platform.startswith("linux"):
            return None
        names = ["cc","ld"]
        if any(os.environ.get(k) for k in ("GCC_EXEC_PREFIX","COMPILER_PATH",
                                           "LIBRARY_PATH","LD_PRELOAD","LD_AUDIT")):
            return None
    try:
        tools = [identity(shutil.which(name)) for name in names]
        if not archive and ("gcc" not in Path(tools[0][0]).name or
                            not tools[1][0].endswith("ld.bfd")):
            return None
        if not archive:
            # Detect a newly installed library shadowing an old resolution,
            # including in a previously nonexistent GCC search directory.
            search = subprocess.run(["cc","-print-search-dirs"],capture_output=True,
                                    text=True,env={**os.environ,"LC_ALL":"C"})
            if search.returncode or search.stderr:
                return None
            dirs = set()
            for line in search.stdout.splitlines():
                if line.startswith(("programs: =", "libraries: =")):
                    dirs.update(line.split("=",1)[1].split(os.pathsep))
            if not dirs or any(not Path(d).is_absolute() for d in dirs):
                return None
            tools.append([[d, identity(d) if Path(d).is_dir() else None]
                          for d in sorted(dirs)])
        return tools
    except (OSError, TypeError, ValueError):
        return None


def dependencies(paths, digest):
    return {path:[identity(path),identity(Path(path).parent),digest(Path(path))]
            for path in sorted(paths)}


def link(store, inputs, archive, objects, cmd, fresh, out, digest, rebuild):
    """Only reuse a verified prior product for an identical ordered link.

    For native GCC/BFD, -t reports actual inputs including startup objects,
    linker scripts and their transitive dependencies. Other native toolchains
    keep linking normally. The authenticated record never supplies a command.
    """
    tools = link_tools(archive) if store.usable else None
    key = [inputs, tools]
    if tools and not rebuild and not out.is_symlink() and out.is_file():
        payload = store.get("link", key)
        if payload is not None:
            try:
                record = json.loads(payload)
                if ((archive or os.access(out,os.X_OK))
                        and out.stat().st_mode & 0o7777 == record["mode"]
                        and digest(out) == record["sha256"]
                        and dependencies(record["files"],digest) == record["files"]):
                    return True
            except (ValueError, KeyError, TypeError, OSError):
                pass
    paths = set()
    if tools and not archive:
        proc = subprocess.run([cmd[0],"-Wl,-t",*cmd[1:]],capture_output=True,text=True)
        if proc.returncode or proc.stderr:
            # Replay via the normal command to preserve diagnostics.
            tools = None
        else:
            seen = set(proc.stdout.splitlines())
            local = {str(obj) for obj in objects}
            paths = seen - local
            if not local <= seen or not paths or any(not Path(p).is_absolute() for p in paths):
                tools = None
            if not tools:
                # Successful link with an unknown trace format. Do not cache it.
                return False
    if archive or not tools:
        if subprocess.run(cmd).returncode:
            raise ValueError("module link failed")
    if tools:
        try:
            record = dict(files=dependencies(paths,digest),sha256=digest(fresh),
                          mode=fresh.stat().st_mode & 0o7777)
            store.put("link", key, json.dumps(record).encode())
        except OSError:
            pass
    return False
