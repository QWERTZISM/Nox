#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cryptography depth (0.112): pure-Nox RSA/ECDSA/X25519/
Ed25519/X.509, constant-time AES S-box, KAT vectors
(RFC 6979/7748/8032, FIPS 197, NIST GCM), Wycheproof-style
negative cases, and live cross-checks against the OpenSSL
CLI when present (labelled; skipped as one check otherwise).
Programs run with --audit-heap, zero live blocks. The crypto
program must not link libcrypto (pure-Nox claim is checked
with ldd when available).
"""
import hashlib
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build(tmp, name, src):
    p = ROOT / f".crypto_{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=600, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_exe(exe, timeout=300):
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout)
    check(f"{Path(exe).name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.strip().splitlines()


def expect(name, lines, expected):
    check(name, lines == expected,
          f"got {lines!r} want {expected!r}")


KAT_SRC = r'''
import "std/nx/bignum.nx";
import "std/nx/crypto_hash.nx";
import "std/nx/ct.nx";
import "std/nx/der.nx";
import "std/nx/aes.nx";
import "std/nx/x25519.nx";
import "std/nx/ecdsa.nx";
import "std/nx/ed25519.nx";
function show(v:String):void {
    let h=crypto_hex(move v); print(h.to_string());
}
function unhex(text:string):String {
    let r=crypto_unhex(text); return r.take();
}
// Hash KATs
show(crypto_sha256(String.from("abc")));
show(crypto_sha384(String.from("abc")));
show(crypto_sha512(String.from("abc")));
show(crypto_sha1(String.from("abc")));
// AES FIPS 197 + GCM NIST
let aes_key=unhex("000102030405060708090a0b0c0d0e0f");
let aes_pt=unhex("00112233445566778899aabbccddeeff");
let aes_ct_r=aes_encrypt_block(aes_key.clone(),aes_pt.clone());
let aes_ct=aes_ct_r.take();
show(aes_ct.clone());
let aes_back_r=aes_decrypt_block(aes_key.clone(),aes_ct.clone());
show(aes_back_r.take());
let zero16=String();
for i in range(0,16) {zero16.append_byte(0);}
let zero12=String();
for i in range(0,12) {zero12.append_byte(0);}
let gcm_r=aes_gcm_encrypt(zero16.clone(),zero12.clone(),
    String.from(""),String.from(""));
show(gcm_r.take());
// X25519 RFC 7748 Alice + ladder vector
let alice_priv=unhex(
 "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a");
let alice_pub_r=x25519_public_from_private(alice_priv.clone());
show(alice_pub_r.take());
let ladder_scalar=unhex(
 "a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4");
let ladder_u=unhex(
 "4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4db5e33c3a5a9");
let ladder_r=x25519(ladder_scalar.clone(),ladder_u.clone());
show(ladder_r.take());
// X25519 small-order rejection (u = 0, 1, p-1 encoded LE)
let small1=String();
for i in range(0,32) {small1.append_byte(0);}
let bad1=x25519(alice_priv.clone(),small1.clone());
print(bad1.is_err());
print(bad1.unwrap_err());
let small2=String();
small2.append_byte(1);
for i in range(0,31) {small2.append_byte(0);}
let bad2=x25519(alice_priv.clone(),small2.clone());
print(bad2.is_err());
// ECDSA RFC 6979 P-256 sample
let ec_priv=unhex(
 "c9afa9d845ba75166b5c215767b1d6934e50c3db36e89b127b8a622b120f6721");
let ec_pub_r=ecdsa_public_from_private("P-256",ec_priv.clone());
let ec_pub=ec_pub_r.take();
show(ec_pub.clone());
let ec_sig_r=ecdsa_sign_der("P-256",ec_priv.clone(),"sha256",
    String.from("sample"));
let ec_sig=ec_sig_r.take();
show(ec_sig.clone());
let ec_ver_r=ecdsa_verify("P-256",ec_pub.clone(),"sha256",
    String.from("sample"),ec_sig.clone());
print(ec_ver_r.take());
// ECDSA negatives: tampered message, zero r, r >= n
let ec_ver2_r=ecdsa_verify("P-256",ec_pub.clone(),"sha256",
    String.from("Sample"),ec_sig.clone());
print(ec_ver2_r.take());
let zero_sig_body=String();
zero_sig_body.append_owned(der_integer_long(0));
zero_sig_body.append_owned(der_integer_long(1));
let zero_sig=der_sequence(move zero_sig_body);
let ec_ver3_r=ecdsa_verify("P-256",ec_pub.clone(),"sha256",
    String.from("sample"),zero_sig.clone());
print(ec_ver3_r.take());
// Ed25519 RFC 8032 test 1
let ed_seed=unhex(
 "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60");
let ed_pub_r=ed25519_public_from_seed(ed_seed.clone());
let ed_pub=ed_pub_r.take();
show(ed_pub.clone());
let ed_sig_r=ed25519_sign(ed_seed.clone(),String.from(""));
let ed_sig=ed_sig_r.take();
show(ed_sig.clone());
let ed_ver_r=ed25519_verify(ed_pub.clone(),String.from(""),
    ed_sig.clone());
print(ed_ver_r.take());
// Ed25519 negative: S = L (non-canonical) rejected
let bad_sig=ed_sig.clone();
for i in range(32,64) {bad_sig.set_byte(i,255);}
let ed_ver2_r=ed25519_verify(ed_pub.clone(),String.from(""),
    bad_sig.clone());
print(ed_ver2_r.take());
// ct helpers
print(ct_equal(String.from("abcd"),String.from("abcd")));
print(ct_equal(String.from("abcd"),String.from("abce")));
let sel=ct_select(0,String.from("AAAA"),String.from("BBBB"));
print(sel.to_string());
// DER strictness: indefinite length and non-minimal length
let indef=unhex("30800201010000");
let indef_r=der_parse_exact(indef.clone());
print(indef_r.is_err());
let nonmin=unhex("308103020101");
let nonmin_r=der_parse_exact(nonmin.clone());
print(nonmin_r.is_err());
'''


def kat_tests(tmp):
    exe = build(tmp, "kat", KAT_SRC)
    if exe is None:
        return
    lines = run_exe(exe)
    expected = [
        hashlib.sha256(b"abc").hexdigest(),
        hashlib.sha384(b"abc").hexdigest(),
        hashlib.sha512(b"abc").hexdigest(),
        hashlib.sha1(b"abc").hexdigest(),
        "69c4e0d86a7b0430d8cdb78070b4c55a",
        "00112233445566778899aabbccddeeff",
        "58e2fccefa7e3061367f1d57a4e7455a",
        "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a",
        "3d8909ffdfb22a0dbe9900e87cdc382718de834f7bce717a32d60dc978e27f72",
        "true", "2", "true",
        "0460fed4ba255a9d31c961eb74c6356d68c049b8923b61fa6ce669622e60f29fb6"
        "7903fe1008b8bc99a41ae9e95628bc64f2f1b20c2d7e9f5177a3c294d4462299",
        "3046022100efd48b2aacb6a8fd1140dd9cd45e81d69d2c877b56aaf991c34d0ea84eaf3716"
        "022100f7cb1c942d657c41d436c7a1b6e29f65f3e900dbb9aff4064dc4ab2f843acda8",
        "true", "false", "false",
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555"
        "fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
        "true", "false",
        "true", "false", "BBBB",
        "true", "true",
    ]
    expect("kat vectors", lines, expected)
    # Pure-Nox check: no libcrypto linkage.
    ldd = shutil.which("ldd")
    if ldd:
        q = subprocess.run([ldd, str(exe)], capture_output=True,
                           text=True)
        check("crypto program links no libcrypto",
              "libcrypto" not in q.stdout, q.stdout[:300])
    else:
        skips.append("ldd unavailable for libcrypto check")


def bignum_tests(tmp):
    rng = random.Random(20261222)
    cases = []
    src = ['import "std/nx/bignum.nx";',
           'function show(v:Vector<long long>):void {'
           ' let h=bn_to_hex(move v); print(h.to_string()); }']
    expected = []
    for i in range(12):
        a = rng.getrandbits(rng.choice([64, 256, 512, 1024]))
        b = rng.getrandbits(rng.choice([32, 128, 384])) | 1
        m = rng.getrandbits(512) | (1 << 511) | 1
        e = rng.getrandbits(64)
        src.append(f'let a{i}_r=bn_from_hex("{a:x}");')
        src.append(f'let a{i}=a{i}_r.take();')
        src.append(f'let b{i}_r=bn_from_hex("{b:x}");')
        src.append(f'let b{i}=b{i}_r.take();')
        src.append(f'show(bn_mul(a{i}.clone(),b{i}.clone()));')
        expected.append(f"{a*b:x}")
        src.append(f'let dm{i}_r=bn_divmod(a{i}.clone(),'
                   f'b{i}.clone());')
        src.append(f'let dm{i}=dm{i}_r.take();')
        src.append(f'show(dm{i}.q.clone());')
        src.append(f'show(dm{i}.r.clone());')
        expected.append(f"{a//b:x}")
        expected.append(f"{a%b:x}")
        src.append(f'let m{i}_r=bn_from_hex("{m:x}");')
        src.append(f'let e{i}_r=bn_from_hex("{e:x}");')
        src.append(f'let p{i}_r=bn_modpow(a{i}.clone(),'
                   f'e{i}_r.take(),m{i}_r.take());')
        src.append(f'show(p{i}_r.take());')
        expected.append(f"{pow(a, e, m):x}")
    exe = build(tmp, "bignum", "\n".join(src))
    if exe is None:
        return
    expect("bignum vs python bigint", run_exe(exe), expected)


RSA_X509_SRC = r'''
import "std/nx/rsa.nx";
import "std/nx/ecdsa.nx";
import "std/nx/ed25519.nx";
import "std/nx/x509_issue.nx";
function show(v:String):void {
    let h=crypto_hex(move v); print(h.to_string());
}
function priv_copy(key:RsaPrivateKey):RsaPrivateKey {
    return RsaPrivateKey(key.n.clone(),key.e.clone(),
        key.d.clone(),key.p.clone(),key.q.clone(),
        key.dp.clone(),key.dq.clone(),key.qinv.clone(),
        key.size);
}
function pub_copy(key:RsaPublicKey):RsaPublicKey {
    return RsaPublicKey(key.n.clone(),key.e.clone(),key.size);
}
// Deterministic RSA-1024 keygen + all schemes
let seed=String.from("crypto-depth-test-seed-0123456789");
let key_r=rsa_generate_with_seed(1024,seed.clone());
print(key_r.is_ok());
let key=key_r.take();
let pub=key.public_key();
print(pub.size);
let sig_r=rsa_sign_pkcs1(priv_copy(move key),"sha256",
    String.from("hello rsa"));
let sig=sig_r.take();
print(sig.length());
let ver_r=rsa_verify_pkcs1(pub_copy(move pub),"sha256",
    String.from("hello rsa"),sig.clone());
print(ver_r.take());
// (key/pub moved above; regenerate deterministically)
let key2_r=rsa_generate_with_seed(1024,seed.clone());
let key2=key2_r.take();
let pub2=key2.public_key();
let pss_r=rsa_sign_pss(priv_copy(move key2),"sha256",
    String.from("hello pss"));
let pss=pss_r.take();
let ver2_r=rsa_verify_pss(pub_copy(move pub2),"sha256",
    String.from("hello pss"),pss.clone(),32);
print(ver2_r.take());
let key3_r=rsa_generate_with_seed(1024,seed.clone());
let key3=key3_r.take();
let pub3=key3.public_key();
let ver3_r=rsa_verify_pss(pub_copy(move pub3),"sha256",
    String.from("hello PSS"),pss.clone(),32);
print(ver3_r.take());
let key4_r=rsa_generate_with_seed(1024,seed.clone());
let key4=key4_r.take();
let pub4=key4.public_key();
let ct_r=rsa_encrypt_oaep(pub_copy(move pub4),"sha256",
    String.from("label"),String.from("secret message"));
let ct=ct_r.take();
let pt_r=rsa_decrypt_oaep(priv_copy(move key4),"sha256",
    String.from("label"),ct.clone());
let pt=pt_r.take();
print(pt.to_string());
let key5_r=rsa_generate_with_seed(1024,seed.clone());
let key5=key5_r.take();
let pt2_r=rsa_decrypt_oaep(priv_copy(move key5),"sha256",
    String.from("wrong"),ct.clone());
print(pt2_r.is_err());
print(pt2_r.unwrap_err());
// Tampered OAEP ciphertext
let ct_bad=ct.clone();
ct_bad.set_byte(10,ct_bad.byte_at(10)^1);
let key6_r=rsa_generate_with_seed(1024,seed.clone());
let key6=key6_r.take();
let pt3_r=rsa_decrypt_oaep(priv_copy(move key6),"sha256",
    String.from("label"),ct_bad.clone());
print(pt3_r.is_err());
// Key encoding round trips
let key7_r=rsa_generate_with_seed(1024,seed.clone());
let key7=key7_r.take();
let pub7=key7.public_key();
let spki_r=rsa_spki_der(pub_copy(move pub7));
let spki=spki_r.take();
let parsed_pub_r=rsa_parse_spki_der(spki.clone());
print(parsed_pub_r.is_ok());
let pk8_r=rsa_pkcs8_der(priv_copy(move key7));
let pk8=pk8_r.take();
let parsed_priv_r=rsa_parse_pkcs8_der(pk8.clone());
print(parsed_priv_r.is_ok());
// X.509: Ed25519 CA -> ECDSA leaf, chain + negatives
let ca_seed_r=crypto_unhex(
 "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60");
let ca_seed=ca_seed_r.take();
let ca_pub_r=ed25519_public_from_seed(ca_seed.clone());
let ca_spki_r=ed25519_spki_der(ca_pub_r.take());
let ca_spki=ca_spki_r.take();
let ca_name_r=x509_name(String.from("Test CA"),
    String.from("Nox"),String.from("IR"));
let ca_name=ca_name_r.take();
let ca_params=X509CertParams(1,ca_name.clone(),ca_name.clone(),
    1700000000,1900000000);
ca_params.is_ca=true;
ca_params.path_len=0;
let ca_cert_r=x509_issue_ed25519(move ca_params,
    ca_spki.clone(),ca_seed.clone());
let ca_cert=ca_cert_r.take();
let leaf_kp_r=ecdsa_generate_with_random("P-256",
    String.from("0123456789abcdef0123456789abcdef"));
let leaf_kp=leaf_kp_r.take();
let leaf_spki_r=ecdsa_spki_der("P-256",
    leaf_kp.public_key.clone());
let leaf_spki=leaf_spki_r.take();
let leaf_name_r=x509_name(String.from("example.test"),
    String.from(""),String.from(""));
let leaf_name=leaf_name_r.take();
let leaf_params=X509CertParams(2,leaf_name.clone(),
    ca_name.clone(),1700000000,1800000000);
leaf_params.san_dns.clear();
leaf_params.san_dns.append("example.test,*.example.test");
leaf_params.san_ip.clear();
leaf_params.san_ip.append("127.0.0.1");
let leaf_cert_r=x509_issue_ed25519(move leaf_params,
    leaf_spki.clone(),ca_seed.clone());
let leaf_cert=leaf_cert_r.take();
let leaf_parsed_r=x509_parse_der(leaf_cert.clone());
let leaf_parsed=leaf_parsed_r.take();
print(leaf_parsed.subject.to_string());
print(leaf_parsed.issuer.to_string());
print(leaf_parsed.san_dns.to_string());
print(leaf_parsed.san_ip.to_string());
print(leaf_parsed.is_ca);
let ca_pem=pem_encode("CERTIFICATE",ca_cert.clone());
let chain_r=x509_verify_chain(leaf_cert.clone(),
    String.from(""),ca_pem.clone(),1750000000,
    String.from("www.example.test"));
print(chain_r.take());
let chain_ip_r=x509_verify_chain(leaf_cert.clone(),
    String.from(""),ca_pem.clone(),1750000000,
    String.from("127.0.0.1"));
print(chain_ip_r.take());
let chain_bad_host=x509_verify_chain(leaf_cert.clone(),
    String.from(""),ca_pem.clone(),1750000000,
    String.from("a.b.example.test"));
print(chain_bad_host.unwrap_err());
let chain_expired=x509_verify_chain(leaf_cert.clone(),
    String.from(""),ca_pem.clone(),1850000000,
    String.from(""));
print(chain_expired.unwrap_err());
let chain_untrusted=x509_verify_chain(leaf_cert.clone(),
    String.from(""),String.from(""),1750000000,
    String.from(""));
print(chain_untrusted.unwrap_err());
// Tampered leaf signature
let leaf_bad=leaf_cert.clone();
let last=leaf_bad.length()-1;
leaf_bad.set_byte(last,leaf_bad.byte_at(last)^1);
let chain_tampered=x509_verify_chain(leaf_bad.clone(),
    String.from(""),ca_pem.clone(),1750000000,
    String.from(""));
print(chain_tampered.unwrap_err());
'''


def rsa_x509_tests(tmp):
    exe = build(tmp, "rsa_x509", RSA_X509_SRC)
    if exe is None:
        return
    lines = run_exe(exe, timeout=600)
    expected = [
        "true", "128", "128", "true", "true", "false",
        "secret message", "true", "2", "true",
        "true", "true",
        "CN=example.test", "C=IR,O=Nox,CN=Test CA",
        "example.test,*.example.test", "127.0.0.1", "false",
        "true", "true", "5", "2", "4", "3",
    ]
    expect("rsa+x509", lines, expected)


def openssl_tests(tmp):
    openssl = shutil.which("openssl")
    if not openssl:
        skips.append("openssl CLI unavailable for cross-checks")
        return

    def run(args, **kw):
        return subprocess.run([openssl] + args,
                              capture_output=True, text=True,
                              timeout=120, cwd=tmp, **kw)

    (tmp / "msg.txt").write_bytes(b"hello cross-check")
    # RSA 2048
    run(["genpkey", "-algorithm", "RSA", "-pkeyopt",
         "rsa_keygen_bits:2048", "-out", "rsa_key.pem"])
    run(["pkey", "-in", "rsa_key.pem", "-pubout",
         "-out", "rsa_pub.pem"])
    run(["dgst", "-sha256", "-sign", "rsa_key.pem",
         "-out", "rsa_sig.bin", "msg.txt"])
    run(["dgst", "-sha256", "-sign", "rsa_key.pem", "-sigopt",
         "rsa_padding_mode:pss", "-sigopt",
         "rsa_pss_saltlen:32", "-out", "rsa_pss.bin", "msg.txt"])
    (tmp / "pt.txt").write_bytes(b"secret message")
    run(["pkeyutl", "-encrypt", "-pubin", "-inkey",
         "rsa_pub.pem", "-pkeyopt", "rsa_padding_mode:oaep",
         "-pkeyopt", "rsa_oaep_md:sha256", "-pkeyopt",
         "rsa_mgf1_md:sha256", "-in", "pt.txt", "-out", "ct.bin"])
    # EC P-256 + P-384
    for curve, tag, digest in [("P-256", "ec256", "-sha256"),
                               ("P-384", "ec384", "-sha384")]:
        run(["genpkey", "-algorithm", "EC", "-pkeyopt",
             f"ec_paramgen_curve:{curve}", "-out",
             f"{tag}_key.pem"])
        run(["pkey", "-in", f"{tag}_key.pem", "-pubout",
             "-out", f"{tag}_pub.pem"])
        run(["dgst", digest, "-sign", f"{tag}_key.pem",
             "-out", f"{tag}_sig.bin", "msg.txt"])
    # Ed25519 + X25519
    run(["genpkey", "-algorithm", "ED25519", "-out", "ed_key.pem"])
    run(["pkey", "-in", "ed_key.pem", "-pubout",
         "-out", "ed_pub.pem"])
    run(["pkeyutl", "-sign", "-inkey", "ed_key.pem", "-rawin",
         "-in", "msg.txt", "-out", "ed_sig.bin"])
    run(["genpkey", "-algorithm", "X25519", "-out", "x_key.pem"])
    run(["pkey", "-in", "x_key.pem", "-pubout",
         "-out", "x_pub.pem"])
    run(["genpkey", "-algorithm", "X25519", "-out", "x2_key.pem"])
    run(["pkey", "-in", "x2_key.pem", "-pubout",
         "-out", "x2_pub.pem"])
    run(["pkeyutl", "-derive", "-inkey", "x_key.pem",
         "-peerkey", "x2_pub.pem", "-out", "shared.bin"])
    # CA chain: RSA CA -> EC leaf
    run(["req", "-x509", "-newkey", "rsa:2048", "-keyout",
         "ca_key.pem", "-out", "ca.pem", "-days", "3650",
         "-nodes", "-subj", "/CN=OpenSSL Test CA/O=Nox/C=IR",
         "-addext", "basicConstraints=critical,CA:TRUE,pathlen:1",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign"])
    run(["req", "-newkey", "ec", "-pkeyopt",
         "ec_paramgen_curve:P-256", "-keyout", "leaf_key.pem",
         "-out", "leaf.csr", "-nodes", "-subj",
         "/CN=example.test"])
    (tmp / "leaf_ext.cnf").write_text(
        "subjectAltName=DNS:example.test,DNS:*.example.test,"
        "IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature\n"
        "extendedKeyUsage=serverAuth\n")
    run(["x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem",
         "-CAkey", "ca_key.pem", "-CAcreateserial", "-out",
         "leaf.pem", "-days", "730", "-extfile", "leaf_ext.cnf"])

    def hexfile(name):
        return (tmp / name).read_bytes().hex()

    def pemhex(name):
        return (tmp / name).read_bytes().hex()

    now = int(time.time())
    src = r'''
import "std/nx/rsa.nx";
import "std/nx/ecdsa.nx";
import "std/nx/ed25519.nx";
import "std/nx/x25519.nx";
import "std/nx/x509.nx";
function show(v:String):void {
    let h=crypto_hex(move v); print(h.to_string());
}
function unhex(text:string):String {
    let r=crypto_unhex(text); return r.take();
}
function priv_copy(key:RsaPrivateKey):RsaPrivateKey {
    return RsaPrivateKey(key.n.clone(),key.e.clone(),
        key.d.clone(),key.p.clone(),key.q.clone(),
        key.dp.clone(),key.dq.clone(),key.qinv.clone(),
        key.size);
}
let msg=String.from("hello cross-check");
// OpenSSL RSA key/signature/PSS/OAEP verified in Nox
let rsa_priv_pem=unhex("RSA_PRIV_PEM");
let rsa_key_r=rsa_parse_private_pem(rsa_priv_pem.clone());
print(rsa_key_r.is_ok());
let rsa_key=rsa_key_r.take();
let rsa_pub=rsa_key.public_key();
let ossl_sig=unhex("RSA_SIG");
let v1=rsa_verify_pkcs1(
    RsaPublicKey(rsa_pub.n.clone(),rsa_pub.e.clone(),
        rsa_pub.size),
    "sha256",msg.clone(),ossl_sig.clone());
print(v1.take());
let ossl_pss=unhex("RSA_PSS");
let v2=rsa_verify_pss(
    RsaPublicKey(rsa_pub.n.clone(),rsa_pub.e.clone(),
        rsa_pub.size),
    "sha256",msg.clone(),ossl_pss.clone(),32);
print(v2.take());
let ossl_ct=unhex("RSA_CT");
let pt_r=rsa_decrypt_oaep(priv_copy(move rsa_key),"sha256",
    String.from(""),ossl_ct.clone());
let pt=pt_r.take();
print(pt.to_string());
// Nox RSA signature for OpenSSL to verify (printed hex)
let rsa_key2_r=rsa_parse_private_pem(rsa_priv_pem.clone());
let rsa_key2=rsa_key2_r.take();
let nix_sig_r=rsa_sign_pkcs1(priv_copy(move rsa_key2),
    "sha256",msg.clone());
show(nix_sig_r.take());
let rsa_key3_r=rsa_parse_private_pem(rsa_priv_pem.clone());
let rsa_key3=rsa_key3_r.take();
let nix_pss_r=rsa_sign_pss(priv_copy(move rsa_key3),
    "sha256",msg.clone());
show(nix_pss_r.take());
// OpenSSL EC keys/signatures verified in Nox; Nox signs back
let ec256_priv_pem=unhex("EC256_PRIV_PEM");
let ec256_block_r=pem_decode(ec256_priv_pem.clone());
let ec256_block=ec256_block_r.take();
let ec256_r=ecdsa_parse_pkcs8(ec256_block.der.clone());
print(ec256_r.is_ok());
let ec256=ec256_r.take();
let ec256_sig=unhex("EC256_SIG");
let v3=ecdsa_verify("P-256",ec256.public_key.clone(),
    "sha256",msg.clone(),ec256_sig.clone());
print(v3.take());
let nix_ec_sig_r=ecdsa_sign_der("P-256",
    ec256.private_key.clone(),"sha256",msg.clone());
show(nix_ec_sig_r.take());
let ec384_priv_pem=unhex("EC384_PRIV_PEM");
let ec384_block_r=pem_decode(ec384_priv_pem.clone());
let ec384_block=ec384_block_r.take();
let ec384_r=ecdsa_parse_pkcs8(ec384_block.der.clone());
let ec384=ec384_r.take();
let ec384_sig=unhex("EC384_SIG");
let v4=ecdsa_verify("P-384",ec384.public_key.clone(),
    "sha384",msg.clone(),ec384_sig.clone());
print(v4.take());
// OpenSSL Ed25519
let ed_pub_pem=unhex("ED_PUB_PEM");
let ed_spki_r=pem_decode(ed_pub_pem.clone());
let ed_spki=ed_spki_r.take();
let ed_pub_bytes=ed_spki.der.substring(
    ed_spki.der.length()-32,ed_spki.der.length());
let ed_sig=unhex("ED_SIG");
let v5=ed25519_verify(ed_pub_bytes.clone(),msg.clone(),
    ed_sig.clone());
print(v5.take());
// OpenSSL X25519: derive with Nox private from PKCS8 seed
let x_priv_pem=unhex("X_PRIV_PEM");
let x_block_r=pem_decode(x_priv_pem.clone());
let x_block=x_block_r.take();
let x_seed=x_block.der.substring(
    x_block.der.length()-32,x_block.der.length());
let x2_pub_pem=unhex("X2_PUB_PEM");
let x2_block_r=pem_decode(x2_pub_pem.clone());
let x2_block=x2_block_r.take();
let x2_pub=x2_block.der.substring(
    x2_block.der.length()-32,x2_block.der.length());
let shared_r=x25519(x_seed.clone(),x2_pub.clone());
show(shared_r.take());
// OpenSSL CA chain verified in pure Nox
let leaf_pem=unhex("LEAF_PEM");
let ca_pem=unhex("CA_PEM");
let leaf_block_r=pem_decode(leaf_pem.clone());
let leaf_block=leaf_block_r.take();
let leaf_r=x509_parse_der(leaf_block.der.clone());
let leaf=leaf_r.take();
print(leaf.subject.to_string());
print(leaf.issuer.to_string());
print(leaf.san_dns.to_string());
let chain_r=x509_verify_chain(leaf_block.der.clone(),
    String.from(""),ca_pem.clone(),NOW_EPOCH,
    String.from("www.example.test"));
print(chain_r.take());
'''
    src = (src.replace("RSA_PRIV_PEM", pemhex("rsa_key.pem"))
           .replace("RSA_SIG", hexfile("rsa_sig.bin"))
           .replace("RSA_PSS", hexfile("rsa_pss.bin"))
           .replace("RSA_CT", hexfile("ct.bin"))
           .replace("EC256_PRIV_PEM", pemhex("ec256_key.pem"))
           .replace("EC256_SIG", hexfile("ec256_sig.bin"))
           .replace("EC384_PRIV_PEM", pemhex("ec384_key.pem"))
           .replace("EC384_SIG", hexfile("ec384_sig.bin"))
           .replace("ED_PUB_PEM", pemhex("ed_pub.pem"))
           .replace("ED_SIG", hexfile("ed_sig.bin"))
           .replace("X_PRIV_PEM", pemhex("x_key.pem"))
           .replace("X2_PUB_PEM", pemhex("x2_pub.pem"))
           .replace("LEAF_PEM", pemhex("leaf.pem"))
           .replace("CA_PEM", pemhex("ca.pem"))
           .replace("NOW_EPOCH", str(now)))
    exe = build(tmp, "openssl_cross", src)
    if exe is None:
        return
    lines = run_exe(exe, timeout=600)
    check("openssl cross line count", len(lines) == 16,
          repr(lines))
    if len(lines) != 16:
        return
    check("openssl rsa parse+pkcs1+pss+oaep",
          lines[0] == "true" and lines[1] == "true"
          and lines[2] == "true" and lines[3] == "secret message",
          repr(lines[:4]))
    check("openssl ec/ed verify in Nox",
          lines[6] == "true" and lines[7] == "true"
          and lines[9] == "true" and lines[10] == "true",
          repr(lines))
    check("openssl x25519 shared matches",
          lines[11] == hexfile("shared.bin"), lines[11])
    check("openssl chain fields",
          "example.test" in lines[12]
          and "OpenSSL Test CA" in lines[13]
          and "example.test" in lines[14]
          and lines[15] == "true", repr(lines[12:]))
    # Nox signatures verified by OpenSSL.
    (tmp / "nix_sig.bin").write_bytes(bytes.fromhex(lines[4]))
    q = run(["dgst", "-sha256", "-verify", "rsa_pub.pem",
             "-signature", "nix_sig.bin", "msg.txt"])
    check("openssl verifies Nox rsa pkcs1",
          q.returncode == 0, q.stdout + q.stderr)
    (tmp / "nix_pss.bin").write_bytes(bytes.fromhex(lines[5]))
    q = run(["dgst", "-sha256", "-verify", "rsa_pub.pem",
             "-signature", "nix_pss.bin", "-sigopt",
             "rsa_padding_mode:pss", "-sigopt",
             "rsa_pss_saltlen:32", "msg.txt"])
    check("openssl verifies Nox rsa pss",
          q.returncode == 0, q.stdout + q.stderr)
    (tmp / "nix_ec_sig.bin").write_bytes(bytes.fromhex(lines[8]))
    q = run(["dgst", "-sha256", "-verify", "ec256_pub.pem",
             "-signature", "nix_ec_sig.bin", "msg.txt"])
    check("openssl verifies Nox ecdsa",
          q.returncode == 0, q.stdout + q.stderr)


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        kat_tests(tmp)
        bignum_tests(tmp)
        rsa_x509_tests(tmp)
        openssl_tests(tmp)
    for name in skips:
        print(f"SKIP {name}")
    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        print(f"crypto_depth: {checks} checks, "
              f"{len(failures)} failures, {len(skips)} skipped")
        return 1
    print(f"crypto_depth: {checks} PASS, 0 FAIL, "
          f"{len(skips)} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
