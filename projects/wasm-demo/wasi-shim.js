// Minimal WASI preview1 shim for Nox wasm32 modules.
//
// A Nox `--target wasm32` module imports a subset of exactly six
// functions from `wasi_snapshot_preview1` (see ../../WASM.md):
// fd_write, proc_exit, clock_time_get, random_get,
// args_sizes_get, args_get — and exports `memory` and `_start`.
// This file implements all six with no dependencies, so the same
// code runs in a browser tab and under Node (test-node.mjs
// imports it unchanged).
//
// Usage:
//   const host = createWasiHost({
//     args: ['demo.wasm', 'name', '120', 'spiral', '42'],
//     onStdout: (text) => ...,   // fd 1, decoded UTF-8 chunks
//     onStderr: (text) => ...,   // fd 2
//   });
//   const { instance } = await WebAssembly.instantiate(module, {
//     wasi_snapshot_preview1: host.imports,
//   });
//   const exitCode = host.start(instance);  // runs _start
//
// proc_exit never returns in WASI; here it throws a WasiExit
// which host.start() converts back into the exit code. A real
// trap (unreachable, out of bounds) still propagates as a
// WebAssembly.RuntimeError — that is a bug, not an exit.

export class WasiExit extends Error {
  constructor(code) {
    super(`proc_exit(${code})`);
    this.code = code;
  }
}

const ERRNO_SUCCESS = 0;
const ERRNO_BADF = 8;   // bad file descriptor
const ERRNO_INVAL = 28; // invalid argument
const ERRNO_NOSYS = 52; // function not implemented

export function createWasiHost(options = {}) {
  const args = (options.args ?? []).map(String);
  const onStdout = options.onStdout ?? (() => {});
  const onStderr = options.onStderr ?? (() => {});
  const encoder = new TextEncoder();
  const decoder = new TextDecoder('utf-8');
  const argBytes = args.map((a) => encoder.encode(a));
  let memory = null;

  function view() {
    // Re-read .buffer every time: memory.grow detaches the old one.
    return new DataView(memory.buffer);
  }
  function bytes() {
    return new Uint8Array(memory.buffer);
  }

  const imports = {
    // fd_write(fd, iovs, iovs_len, nwritten_ptr) -> errno
    // Each iovec is { buf: u32, buf_len: u32 } in linear memory.
    fd_write(fd, iovs, iovsLen, nwrittenPtr) {
      if (fd !== 1 && fd !== 2) return ERRNO_BADF;
      const mem = bytes();
      const dv = view();
      let written = 0;
      let text = '';
      for (let i = 0; i < iovsLen; i++) {
        const buf = dv.getUint32(iovs + i * 8, true);
        const len = dv.getUint32(iovs + i * 8 + 4, true);
        // stream:true keeps a multi-byte UTF-8 sequence split
        // across iovecs intact.
        text += decoder.decode(mem.subarray(buf, buf + len), { stream: true });
        written += len;
      }
      if (text) (fd === 1 ? onStdout : onStderr)(text);
      dv.setUint32(nwrittenPtr, written, true);
      return ERRNO_SUCCESS;
    },

    // proc_exit(code) -> noreturn
    proc_exit(code) {
      throw new WasiExit(code | 0);
    },

    // clock_time_get(clock_id, precision: i64, result_ptr) -> errno
    // clock 0 = realtime, 1 = monotonic; result is u64 nanoseconds.
    clock_time_get(clockId, _precision, resultPtr) {
      let ns;
      if (clockId === 0) {
        ns = BigInt(Date.now()) * 1000000n;
      } else if (clockId === 1) {
        ns = BigInt(Math.round(performance.now() * 1e6));
      } else {
        return ERRNO_INVAL;
      }
      view().setBigUint64(resultPtr, ns, true);
      return ERRNO_SUCCESS;
    },

    // random_get(buf, buf_len) -> errno, from the platform CSPRNG.
    random_get(buf, bufLen) {
      const mem = bytes();
      // getRandomValues accepts at most 65536 bytes per call.
      for (let off = 0; off < bufLen; off += 65536) {
        const n = Math.min(65536, bufLen - off);
        crypto.getRandomValues(mem.subarray(buf + off, buf + off + n));
      }
      return ERRNO_SUCCESS;
    },

    // args_sizes_get(argc_ptr, argv_buf_size_ptr) -> errno
    args_sizes_get(argcPtr, argvBufSizePtr) {
      const dv = view();
      const total = argBytes.reduce((sum, b) => sum + b.length + 1, 0);
      dv.setUint32(argcPtr, argBytes.length, true);
      dv.setUint32(argvBufSizePtr, total, true);
      return ERRNO_SUCCESS;
    },

    // args_get(argv_ptr, argv_buf_ptr) -> errno
    // argv is an array of u32 pointers into the NUL-terminated
    // strings packed at argv_buf.
    args_get(argvPtr, argvBufPtr) {
      const mem = bytes();
      const dv = view();
      let cursor = argvBufPtr;
      argBytes.forEach((b, i) => {
        dv.setUint32(argvPtr + i * 4, cursor, true);
        mem.set(b, cursor);
        cursor += b.length;
        mem[cursor] = 0;
        cursor += 1;
      });
      return ERRNO_SUCCESS;
    },
  };

  return {
    imports,
    // Bind the instance memory, run _start, return the exit code
    // (0 when _start returns normally, else the proc_exit code —
    // 101 for a Nox panic).
    start(instance) {
      memory = instance.exports.memory;
      try {
        instance.exports._start();
        return 0;
      } catch (err) {
        if (err instanceof WasiExit) return err.code;
        throw err;
      }
    },
  };
}
