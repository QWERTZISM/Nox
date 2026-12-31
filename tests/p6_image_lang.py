#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P6 tranche I (5.9/5.10 images + 1.18/1.19/1.20/4.27
language audit): std/image_codecs.nx (GIF LZW decode/encode,
BMP codec, JPEG baseline DCT decode, WebP header parse
only) and std/fixed_array.nx (FixedArray, checked
bitfields, safe TaggedValue, split views).

Differential oracle: Pillow (PIL) generates fixtures and
decodes Nox-encoded output. JPEG chroma-subsampled cases
use a smooth gradient and a tolerance, because Nox uses
nearest-neighbour upsampling where libjpeg uses fancy
upsampling (labelled in the module); 4:4:4/gray are
near-exact. WebP pixel decode is labelled err 3, checked
as such. Programs run with --audit-heap.

Audit findings (probes at the bottom assert current
behaviour, so a language change flags here):
1.18 field-disjoint borrows: NO syntax -- `borrow_mut p.x`
  does not parse (expected `as` after the owner name);
  whole-owner borrow/borrow_mut and group borrowing (two
  mutable aliases of the SAME owner) work and observe each
  other's writes; shared-then-exclusive upgrade rejected.
  Substitute: FixedArray.split_views (disjoint index
  ranges, owner-revalidated, not borrows).
1.19 fixed arrays: local `let a:int[4]=[...]` works,
  len(a) works, short initializer zero-pads, excess
  initializer is a compile error, constant OOB index is a
  runtime trap (101), not a compile error. NO parameter,
  return, struct/class-field, nested `int[2][3]`, or
  const-generic `int[N]` form; no whole-array assignment
  or equality (`b=a`, `a==b` do not parse). Substitute:
  FixedArray<T> (length fixed at construction).
1.20 bitfields: NO declaration syntax in struct or class
  (`x:int:3` does not parse; deliberate exclusion per
  LANGUAGE.md). packed struct exists. Substitute:
  bitfield_get/set (checked width/offset, no truncation).
4.27 unsafe unions: `union U { i:long long; f:double; }`
  exists; field access outside `unsafe` is a compile
  error, inside it reinterprets bytes (verified f64 1.5
  <-> its bit pattern). No payload enums (`enum U {
  i(int) }` does not parse) and no union match.
  Substitute for safe code: TaggedValue (kind-checked).
"""
import io, os, random, struct, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build_env():
    env = dict(os.environ)
    llvm = Path.home() / "workspace/llvm-local/root/usr/lib" \
        / "x86_64-linux-gnu"
    if llvm.is_dir():
        env["LD_LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LD_LIBRARY_PATH", "")
        env["LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LIBRARY_PATH", "")
    return env

def run_nix(name, src, audit=True):
    p = ROOT / f".p6_{name}.nx"
    p.write_text(src)
    tmp = Path(tempfile.mkdtemp(prefix="p6-"))
    exe = tmp / name
    try:
        r = subprocess.run([FRONTEND, "build", str(p),
                            "--audit-heap", "-O2", "-o", str(exe)],
                           capture_output=True, text=True,
                           timeout=900, cwd=ROOT, env=build_env())
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:1200])
    if r.returncode != 0:
        return []
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=600, env=build_env())
    check(f"{name} heap-audit", q.returncode == 0 and
          (not audit
           or "0 live blocks, 0 live bytes" in q.stderr),
          f"rc={q.returncode} err={q.stderr[:300]!r} "
          f"out={q.stdout[:300]!r}")
    return q.stdout.splitlines()

def save_bytes(im, fmt, **kw):
    buf = io.BytesIO()
    im.save(buf, fmt, **kw)
    return buf.getvalue()

def fixtures():
    random.seed(7)
    fx = {}
    pal = Image.new("P", (64, 48))
    pal.putpalette([c for i in range(256)
                    for c in (i, 255 - i, (i * 37) % 256)])
    pal.putdata([random.randrange(256) for _ in range(64 * 48)])
    fx["gif_random"] = (save_bytes(pal, "GIF"), pal)
    grad = Image.new("P", (31, 17))
    grad.putpalette(pal.getpalette())
    grad.putdata([(x * 8 + y) % 256
                  for y in range(17) for x in range(31)])
    fx["gif_interlace"] = (save_bytes(grad, "GIF", interlace=True),
                           grad)
    trans = Image.new("RGBA", (13, 9))
    trans.putdata([(200, 30, 30, 0 if (x + y) % 3 == 0 else 255)
                   for y in range(9) for x in range(13)])
    fx["gif_trans"] = (save_bytes(trans, "GIF"), None)
    f1 = Image.new("RGB", (10, 8), (255, 0, 0))
    f2 = Image.new("RGB", (10, 8), (0, 0, 255))
    buf = io.BytesIO()
    f1.save(buf, "GIF", save_all=True, append_images=[f2],
            duration=100, loop=0)
    fx["gif_anim"] = (buf.getvalue(), f1)
    fx["bmp_pal"] = (save_bytes(pal, "BMP"), pal)
    rgb = Image.new("RGB", (19, 11))
    rgb.putdata([((x * 13) % 256, (y * 23) % 256,
                  ((x + y) * 7) % 256)
                 for y in range(11) for x in range(19)])
    fx["bmp_rgb"] = (save_bytes(rgb, "BMP"), rgb)
    mono = Image.new("1", (21, 5))
    mono.putdata([255 if (x + y) % 2 else 0
                  for y in range(5) for x in range(21)])
    fx["bmp_1bpp"] = (save_bytes(mono, "BMP"), mono)
    # Hand-crafted top-down 24bpp BMP (PIL writes bottom-up).
    w, h = 5, 3
    stride = ((24 * w + 31) // 32) * 4
    rows = b""
    for y in range(h):
        row = b"".join(bytes([y * 40, x * 50, 200])
                       for x in range(w))
        rows += row + b"\0" * (stride - len(row))
    hdr = b"BM" + struct.pack("<IHHI", 54 + len(rows), 0, 0, 54)
    hdr += struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 24, 0,
                       len(rows), 2835, 2835, 0, 0)
    fx["bmp_topdown"] = (hdr + rows, None)
    # Hand-crafted BITMAPCOREHEADER 8bpp BMP.
    w, h = 4, 2
    stride = ((8 * w + 31) // 32) * 4
    palette = b"".join(bytes([i, i, 255 - i]) for i in range(256))
    rows = bytes([3, 2, 1, 0]) + b"\0" * (stride - 4)
    rows += bytes([0, 1, 2, 3]) + b"\0" * (stride - 4)
    off = 14 + 12 + len(palette)
    hdr = b"BM" + struct.pack("<IHHI", off + len(rows), 0, 0, off)
    hdr += struct.pack("<IHHHH", 12, w, h, 1, 8)
    fx["bmp_core"] = (hdr + palette + rows, None)
    smooth = Image.new("RGB", (64, 48))
    smooth.putdata([(x * 4, y * 5, (x + y) * 2)
                    for y in range(48) for x in range(64)])
    for nm, kw in [("jpg444", {"subsampling": 0}),
                   ("jpg422", {"subsampling": 1}),
                   ("jpg420", {"subsampling": 2}),
                   ("jpgprog", {"progressive": True}),
                   ("jpgrst", {"subsampling": 2,
                               "restart_marker_blocks": 2})]:
        fx[nm] = (save_bytes(smooth, "JPEG", quality=92, **kw),
                  smooth)
    fx["jpggray"] = (save_bytes(smooth.convert("L"), "JPEG",
                                quality=92), smooth.convert("L"))
    fx["webp_lossy"] = (save_bytes(smooth, "WEBP", quality=90),
                        smooth)
    fx["webp_lossless"] = (save_bytes(smooth, "WEBP",
                                      lossless=True), smooth)
    alpha = Image.new("RGBA", (20, 14))
    alpha.putdata([(x * 12, y * 18, 100, (x * 12) % 256)
                   for y in range(14) for x in range(20)])
    fx["webp_alpha"] = (save_bytes(alpha, "WEBP", lossless=True),
                        alpha)
    buf = io.BytesIO()
    f1.save(buf, "WEBP", save_all=True, append_images=[f2],
            duration=100, loop=0)
    fx["webp_anim"] = (buf.getvalue(), f1)
    return fx

HDR = '''
import "std/image_codecs.nx";
import "std/fixed_array.nx";
function unhex(h:string):String {
    let out=String(); let i:long long=0;
    while i<len(h) { let v:long long=0;
        for k in range(0,2) { let c=(long long)h[i+k];
            if c>=48 && c<=57 {v=v*16+(c-48);}
            else {v=v*16+(c-87);} }
        out.append_byte((unsigned char)v); i=i+2; }
    return move out;
}
function hexof(s:String):String {
    let digits="0123456789abcdef"; let out=String();
    for i in range(0,s.length()) {
        let b=(long long)s.byte_at(i);
        out.append_byte(digits[b/16]);
        out.append_byte(digits[b%16]); }
    return move out;
}
function show_img(tag:string,r:Result<RgbaImage,int>):void {
    print(tag);
    if r.is_err() {print(r.unwrap_err());}
    else {let im=r.take(); print(im.width); print(im.height);
        let h=hexof(im.pixels.clone()); print(h.to_string());}
}
function show_bytes(tag:string,r:Result<String,int>):void {
    print(tag);
    if r.is_err() {print(r.unwrap_err());}
    else {let b=r.take(); let h=hexof(move b);
        print(h.to_string());}
}
'''

def main():
    fx = fixtures()
    body = []
    decoders = {"gif": "gif_decode", "bmp": "bmp_decode",
                "jpg": "jpeg_decode"}
    for name, (data, _im) in fx.items():
        if name.startswith("webp"):
            body.append(f'let d_{name}=unhex("{data.hex()}");')
            body.append(f'print("{name}_info");')
            body.append(f'let wi_{name}=webp_info(d_{name}.clone());')
            body.append(
                f'if wi_{name}.is_err() '
                f'{{print(wi_{name}.unwrap_err());}} else '
                f'{{let inf=wi_{name}.take(); print(inf.width); '
                f'print(inf.height); print(inf.kind); '
                f'print(inf.has_alpha); '
                f'print(inf.has_animation); print(inf.frames);}}')
            body.append(f'show_img("{name}_dec",'
                        f'webp_decode(move d_{name}));')
        else:
            fn = decoders[name[:3]]
            body.append(f'let d_{name}=unhex("{data.hex()}");')
            body.append(f'show_img("{name}",{fn}(move d_{name}));')
    # Frame counts, JPEG info, error paths.
    body.append(f'let fc=unhex("{fx["gif_anim"][0].hex()}");')
    body.append('print("gif_frames");')
    body.append('let fcr=gif_frame_count(move fc);')
    body.append('if fcr.is_err() {print(fcr.unwrap_err());}'
                ' else {print(fcr.unwrap());}')
    body.append(f'let jp=unhex("{fx["jpgprog"][0].hex()}");')
    body.append('print("jpgprog_info");')
    body.append('let jir=jpeg_info(move jp);')
    body.append('if jir.is_err() {print(jir.unwrap_err());} else '
                '{let ji=jir.take(); print(ji.width); '
                'print(ji.height); print(ji.components); '
                'print(ji.progressive);}')
    for tag, fn, raw in [
            ("err_gif_magic", "gif_decode", b"NOTGIF1234567"),
            ("err_gif_trunc", "gif_decode",
             fx["gif_random"][0][:40]),
            ("err_bmp_magic", "bmp_decode", b"ZZ" + b"\0" * 60),
            ("err_bmp_trunc", "bmp_decode",
             fx["bmp_rgb"][0][:60]),
            ("err_jpg_magic", "jpeg_decode", b"\xff\xd8\xff\xd9"),
            ("err_webp_magic", "webp_decode", b"RIFF1234WEBP"),
            ("err_webp_trunc", "webp_decode",
             fx["webp_lossy"][0][:24])]:
        body.append(f'let e_{tag}=unhex("{raw.hex()}");')
        body.append(f'show_img("{tag}",{fn}(move e_{tag}));')
    # Encoders: exact-palette GIF (random 200 colours, alpha),
    # >256 colours err 3, BMP 24/32.
    random.seed(11)
    colors = [(random.randrange(256), random.randrange(256),
               random.randrange(256)) for _ in range(200)]
    enc = Image.new("RGBA", (48, 32))
    enc.putdata([colors[random.randrange(200)] +
                 (0 if i % 17 == 0 else 255,)
                 for i in range(48 * 32)])
    body.append(f'let enc_rgba=unhex("{enc.tobytes().hex()}");')
    body.append('show_bytes("enc_gif",gif_encode_rgba('
                '48,32,enc_rgba.clone()));')
    body.append('show_bytes("enc_bmp32",bmp_encode_rgba('
                '48,32,enc_rgba.clone(),32));')
    body.append('show_bytes("enc_bmp24",bmp_encode_rgba('
                '48,32,enc_rgba.clone(),24));')
    many = Image.new("RGBA", (32, 32))
    many.putdata([(i % 256, i // 256, (i * 7) % 256, 255)
                  for i in range(32 * 32)])
    body.append(f'let many_rgba=unhex("{many.tobytes().hex()}");')
    body.append('show_bytes("enc_gif_many",gif_encode_rgba('
                '32,32,many_rgba.clone()));')
    # FixedArray / bitfield / TaggedValue runtime behaviour.
    body.append('''
print("fixed");
let far=FixedArray<long long>.filled(4,7); let fa=far.take();
let _fs1=fa.set(1,9); let _fs2=fa.set(9,1);
print(fa.length()); print(fa.at(1)); print(_fs2.is_err());
let fg=fa.get(9); print(fg.is_none());
let fspr=fa.split_views(2); let fsp=fspr.take();
print(fsp.left.length()); print(fsp.right.length());
let _fs3=fa.view_set(fsp.left,0,3); print(fa.at(0));
print(fa.view_at(fsp.right,0));
let fbad=fa.split_views(5); print(fbad.is_err());
let fex=FixedArray<long long>.exact(fa.to_vector(),3);
print(fex.is_err());
fa.reverse(); print(fa.at(0)); print(fa.at(3));
fa.rotate_left(1); print(fa.at(0));
let bg1=bitfield_get_checked(171,4,4); print(bg1.unwrap());
let bg2=bitfield_get_checked(-1,60,4); print(bg2.unwrap());
let bs1=bitfield_set_checked(0,8,8,205); print(bs1.unwrap());
let bs2=bitfield_set_checked(0,0,4,16); print(bs2.is_err());
let bs3=bitfield_set_checked(255,4,4,0); print(bs3.unwrap());
let bs4=bitfield_get_checked(0,63,2); print(bs4.is_err());
let tv=TaggedValue.of_double(2.5);
print(tv.kind); print(tv.is_double());
let tvi=tv.as_int(); print(tvi.is_err());
let tvd=tv.as_double(); print(tvd.unwrap());
let tt=TaggedValue.of_text(String.from("hi"));
let ttt=tt.as_text(); let tts=ttt.take();
print(tts.to_string());
''')
    lines = run_nix("image_lang", HDR + "\n".join(body))
    # Parse tagged sections.
    sections = {}
    cur = None
    known = set(fx) | {f"{n}_info" for n in fx} \
        | {f"{n}_dec" for n in fx} | {
        "gif_frames", "jpgprog_info", "enc_gif", "enc_bmp32",
        "enc_bmp24", "enc_gif_many", "fixed",
        "err_gif_magic", "err_gif_trunc", "err_bmp_magic",
        "err_bmp_trunc", "err_jpg_magic", "err_webp_magic",
        "err_webp_trunc"}
    for line in lines:
        if line in known:
            cur = line
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(line)
    def pixels_of(name):
        sec = sections.get(name, [])
        if len(sec) != 3:
            return None
        return int(sec[0]), int(sec[1]), bytes.fromhex(sec[2])
    for name, (data, im) in fx.items():
        if name.startswith("webp") or name == "jpgprog":
            continue
        got = pixels_of(name)
        check(f"{name} decoded", got is not None,
              f"section={sections.get(name)}")
        if got is None:
            continue
        ref_im = Image.open(io.BytesIO(data)).convert("RGBA")
        ref = ref_im.tobytes()
        check(f"{name} dims", got[:2] == ref_im.size,
              f"{got[:2]} vs {ref_im.size}")
        if name.startswith("jpg"):
            diffs = [abs(a - b) for a, b in zip(got[2], ref)]
            tol = 2 if name in ("jpg444", "jpggray") else 6
            check(f"{name} pixels tol{tol}",
                  max(diffs) <= tol,
                  f"maxdiff={max(diffs)} "
                  f"mean={sum(diffs)/len(diffs):.3f}")
        elif name == "gif_trans":
            # PIL keeps RGB under alpha 0; Nox canvas is
            # transparent black there (labelled semantics).
            want = b"".join(
                bytes([0, 0, 0, 0]) if ref[i + 3] == 0
                else ref[i:i + 4]
                for i in range(0, len(ref), 4))
            check(f"{name} pixels exact", got[2] == want)
        else:
            check(f"{name} pixels exact", got[2] == ref,
                  f"len {len(got[2])} vs {len(ref)}")
    # Hand-crafted BMP expectations (no PIL reference image).
    got = pixels_of("bmp_topdown")
    if got:
        px = [got[2][i:i + 4] for i in range(0, len(got[2]), 4)]
        check("bmp_topdown pixels",
              px[0] == bytes([200, 0, 0, 255])
              and px[14] == bytes([200, 200, 80, 255]),
              f"{px[0].hex()} {px[14].hex()}")
    got = pixels_of("bmp_core")
    if got:
        px = [got[2][i:i + 4] for i in range(0, len(got[2]), 4)]
        check("bmp_core pixels",
              px[0] == bytes([255, 0, 0, 255])
              and px[1] == bytes([254, 1, 1, 255])
              and px[4] == bytes([252, 3, 3, 255]),
              f"{px[0].hex()} {px[7].hex()}")
    check("gif_anim first frame red",
          (pixels_of("gif_anim") or (0, 0, b"\0"))[2][:4]
          == bytes([255, 0, 0, 255]))
    check("gif_frames", sections.get("gif_frames") == ["2"],
          f"{sections.get('gif_frames')}")
    check("jpgprog decode err3",
          sections.get("jpgprog") == ["3"],
          f"{sections.get('jpgprog')}")
    check("jpgprog info",
          sections.get("jpgprog_info")
          == ["64", "48", "3", "true"],
          f"{sections.get('jpgprog_info')}")
    webp_expect = {
        "webp_lossy": ["64", "48", "0", "false", "false", "1"],
        "webp_lossless": ["64", "48", "1", "false", "false", "1"],
        "webp_alpha": ["20", "14", "1", "true", "false", "1"],
        "webp_anim": ["10", "8", "2", "false", "true", "2"],
    }
    for name, want in webp_expect.items():
        check(f"{name} info",
              sections.get(f"{name}_info") == want,
              f"{sections.get(f'{name}_info')} vs {want}")
        check(f"{name} decode err3 labelled",
              sections.get(f"{name}_dec") == ["3"],
              f"{sections.get(f'{name}_dec')}")
    for tag in ["err_gif_magic", "err_gif_trunc", "err_bmp_magic",
                "err_bmp_trunc", "err_jpg_magic",
                "err_webp_magic", "err_webp_trunc"]:
        check(tag, sections.get(tag) == ["1"],
              f"{sections.get(tag)}")
    # Encoder output decoded by PIL.
    sec = sections.get("enc_gif", [])
    check("enc_gif produced", len(sec) == 1 and sec[0] != "3",
          f"{sec[:1]}")
    if len(sec) == 1 and len(sec[0]) > 10:
        got = Image.open(io.BytesIO(bytes.fromhex(sec[0])))
        got_rgba = got.convert("RGBA")
        want = enc.copy()
        # Alpha<128 -> transparent (RGB zeroed by palette slot);
        # other alpha -> opaque.
        wp = [(0, 0, 0, 0) if a < 128 else (r, g, b, 255)
              for r, g, b, a in want.getdata()]
        check("enc_gif PIL roundtrip",
              list(got_rgba.getdata()) == wp,
              f"mode={got.mode} size={got.size}")
    for tag, bpp in [("enc_bmp32", 32), ("enc_bmp24", 24)]:
        sec = sections.get(tag, [])
        ok = len(sec) == 1 and len(sec[0]) > 10
        check(f"{tag} produced", ok, f"{sec[:1]}")
        if ok:
            raw = bytes.fromhex(sec[0])
            check(f"{tag} bpp field",
                  struct.unpack_from("<H", raw, 28)[0] == bpp)
            got = Image.open(io.BytesIO(raw)).convert("RGB")
            check(f"{tag} PIL roundtrip",
                  got.tobytes()
                  == enc.convert("RGB").tobytes())
    check("enc_gif_many err3",
          sections.get("enc_gif_many") == ["3"],
          f"{sections.get('enc_gif_many')}")
    check("fixed section",
          sections.get("fixed") == [
              "4", "9", "true", "true", "2", "2", "3", "7",
              "true", "true", "7", "3", "7", "10", "15",
              "52480", "true", "15", "true", "1", "true",
              "true", "2.5", "hi"],
          f"{sections.get('fixed')}")
    audit_probes()
    print(f"p6_image_lang: {checks} checks, "
          f"{len(failures)} failures")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

def audit_probes():
    # (name, source, compiles?) -- current behaviour, see
    # the module docstring for the findings these pin down.
    probes = [
        ("field_disjoint_borrow",
         "class P { public let x:int; public let y:int; "
         "public constructor(){self.x=1;self.y=2;} } "
         "let p=P(); borrow_mut p.x as a { print(a); }", False),
        ("whole_owner_borrow",
         "class P { public let x:int; "
         "public constructor(){self.x=1;} } let p=P(); "
         "borrow_mut p as a { a.x=2; } print(p.x);", True),
        ("group_borrow_two_mut",
         "class P { public let x:int; "
         "public constructor(){self.x=1;} } let p=P(); "
         "borrow_mut p as a { borrow_mut p as b { a.x=2; "
         "print(b.x); } }", True),
        ("shared_then_exclusive",
         "class P { public let x:int; "
         "public constructor(){self.x=1;} } let p=P(); "
         "borrow p as a { borrow_mut p as b { print(a.x); } }",
         False),
        ("fixed_array_local",
         "let a:int[4]=[1,2,3,4]; print(len(a)+a[3]);", True),
        ("fixed_array_param",
         "function f(a:int[4]):int { return a[0]; } print(1);",
         False),
        ("fixed_array_return",
         "function f():int[2] { let a:int[2]=[3,4]; "
         "return a; } print(1);", False),
        ("fixed_array_struct_field",
         "struct S { v:int[3]; } print(1);", False),
        ("fixed_array_nested",
         "let a:int[2][3]=[[1,2,3],[4,5,6]]; print(a[1][2]);",
         False),
        ("fixed_array_const_generic",
         "function f<N>(a:int[N]):int { return a[0]; } "
         "print(1);", False),
        ("fixed_array_assign",
         "let a:int[2]=[1,2]; let b:int[2]=[3,4]; b=a; "
         "print(b[0]);", False),
        ("fixed_array_excess_init",
         "let a:int[2]=[1,2,3]; print(a[0]);", False),
        ("bitfield_struct",
         "struct S { x:int:3; y:int:5; } print(1);", False),
        ("bitfield_class",
         "class S { public let x:int:3; "
         "public constructor(){self.x=1;} } print(1);", False),
        ("packed_struct",
         "packed struct S { a:unsigned char; b:int; } "
         "let s=S(1,2); print(s.b);", True),
        ("union_unsafe_access",
         "union U { i:long long; f:double; } let u=U(0); "
         "unsafe { u.f=1.5; print(u.i); }", True),
        ("union_safe_access_rejected",
         "union U { i:int; f:double; } let u=U(1); "
         "print(u.i);", False),
        ("payload_enum",
         "enum U { i(int), f(double) } print(1);", False),
    ]
    for name, src, compiles in probes:
        p = ROOT / f".p6_audit_{name}.nx"
        p.write_text(src + "\n")
        try:
            r = subprocess.run([FRONTEND, "check", str(p)],
                               capture_output=True, text=True,
                               timeout=300, cwd=ROOT,
                               env=build_env())
        finally:
            p.unlink(missing_ok=True)
        check(f"audit {name}", (r.returncode == 0) == compiles,
              f"rc={r.returncode} "
              f"{(r.stdout + r.stderr)[:200]}")
    # Runtime pins: zero-padded short init, OOB trap,
    # union reinterpretation, group-borrow visibility.
    lines = run_nix("audit_runtime", """
import "std/string.nx";
union U { i:long long; f:double; }
class P { public let x:int;
    public constructor(){self.x=1;} }
let a:int[4]=[1,2,3];
print(len(a)); print(a[3]);
let u=U(0);
unsafe { u.f=1.5; print(u.i); }
let p=P();
borrow_mut p as m { borrow_mut p as n { m.x=7;
    print(n.x); } }
print(p.x);
""", audit=False)
    check("audit runtime values",
          lines == ["4", "0", "4609434218613702656", "7", "7"],
          f"{lines}")
    p = ROOT / ".p6_audit_oob.nx"
    p.write_text("let a:int[4]=[1,2,3,4]; print(a[4]);\n")
    tmp = Path(tempfile.mkdtemp(prefix="p6-oob-"))
    exe = tmp / "oob"
    try:
        r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=300, cwd=ROOT,
                           env=build_env())
    finally:
        p.unlink(missing_ok=True)
    check("audit oob builds (no const check)",
          r.returncode == 0, (r.stdout + r.stderr)[:300])
    if r.returncode == 0:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=60, env=build_env())
        check("audit oob traps 101", q.returncode == 101,
              f"rc={q.returncode} out={q.stdout!r}")

if __name__ == "__main__":
    sys.exit(main())
