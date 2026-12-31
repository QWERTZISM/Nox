// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/int_loop.nx (i64, same recurrence).
fn main() {
    let mut x: i64 = 123456789;
    let mut i: i64 = 0;
    while i < 200_000_000 {
        x = (((x ^ (x >> 13)) * 1103515245) + 12345 + i) & 2147483647;
        i += 1;
    }
    println!("{}", x);
}
