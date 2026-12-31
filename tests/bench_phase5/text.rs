// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/text_string.nx: owned amortized
// String append 6000x"abcdefgh", then byte scan; 2 rounds.
fn build_scan() -> i64 {
    let mut s = String::new();
    let mut i: i64 = 0;
    while i < 6000 {
        s.push_str("abcdefgh");
        i += 1;
    }
    let bytes = s.as_bytes();
    let n = bytes.len() as i64;
    let mut count: i64 = 0;
    let mut sum: i64 = 0;
    for &b in bytes {
        if b == 99 {
            count += 1;
        }
        sum += b as i64;
    }
    count * 1000000 + sum + n
}
fn main() {
    let mut total: i64 = 0;
    for _ in 0..2 {
        total += build_scan();
    }
    println!("{}", total);
}
