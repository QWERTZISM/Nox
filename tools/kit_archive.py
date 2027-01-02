# SPDX-License-Identifier: MIT
"""Package a staged Nox kit with canonical metadata and ordering."""
import gzip
import os
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
import zipfile


def members(root):
    for path in [root, *sorted(root.rglob("*"))]:
        mode = path.lstat().st_mode
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
            raise ValueError(f"unsupported kit member {path}")
        perms = 0o755 if stat.S_ISDIR(mode) or mode & 0o111 else 0o644
        yield path, path.relative_to(root.parent).as_posix(), perms


def archive(root, output):
    if not root.is_dir() or output.resolve().is_relative_to(root.resolve()):
        raise ValueError("archive requires a staging directory and external output")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        pending = Path(tmp) / "kit"
        if output.name.endswith(".tar.gz"):
            with pending.open("wb") as stream, gzip.GzipFile(
                    filename="", mode="wb", fileobj=stream, mtime=0) as gz, \
                    tarfile.open(fileobj=gz, mode="w|") as tar:
                for path, name, mode in members(root):
                    info = tarfile.TarInfo(name)
                    info.mode = mode
                    if path.is_dir():
                        info.type = tarfile.DIRTYPE
                        tar.addfile(info)
                    else:
                        info.size = path.stat().st_size
                        with path.open("rb") as src:
                            tar.addfile(info, src)
        elif output.suffix == ".zip":
            with zipfile.ZipFile(pending, "w") as z:
                for path, name, mode in members(root):
                    directory = path.is_dir()
                    info = zipfile.ZipInfo(name + ("/" if directory else ""))
                    info.create_system = 3
                    info.external_attr = ((stat.S_IFDIR if directory else stat.S_IFREG)
                                          | mode) << 16
                    if directory:
                        info.external_attr |= 0x10
                    info.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(info, b"" if directory else path.read_bytes())
        else:
            raise ValueError("expected .tar.gz or .zip")
        pending.chmod(0o644)
        os.replace(pending, output)


if __name__ == "__main__":
    archive(Path(sys.argv[1]), Path(sys.argv[2]))
