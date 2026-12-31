# SPDX-License-Identifier: MIT
"""Cache delivery must validate the source stream and the staged copy."""
import hashlib
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

nx = runpy.run_path(str(Path(__file__).resolve().parents[1] / "nx"))
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    source, out = root / "artifact", root / "out"
    data = bytes(range(256)) * 3000
    source.write_bytes(data)
    out.write_bytes(b"previous")
    expected = hashlib.sha256(data).hexdigest()
    deliver = nx["_deliver"]
    write = os.write

    def corrupt(fd, view):
        return write(fd, b"!" + bytes(view[1:]))

    def short(fd, view):
        return write(fd, view[:8191])

    for writer, stamp in ((write, "0"*64), (corrupt, expected)):
        with patch.object(os, "write", writer):
            try:
                deliver(source, out, 0o755, stamp)
            except ValueError:
                pass
            else:
                raise AssertionError("corrupted delivery accepted")
        assert out.read_bytes() == b"previous"
        assert set(root.iterdir()) == {source, out}
    with patch.object(os, "write", short):
        deliver(source, out, 0o755, expected)
    assert out.read_bytes() == data
    print("Cache stream, readback, cleanup and partial writes passed")
