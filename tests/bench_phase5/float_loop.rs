// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/float_loop.nx (f64, same recurrence).
fn main() {
    let mut x: f64 = 1.0;
    let mut y: f64 = 2.0;
    let mut i: i64 = 0;
    while i < 50_000_000 {
        x = x * 0.75 + y * 0.25;
        y = y * 0.625 + x * 0.375;
        i += 1;
    }
    println!("{}", (x * 1000000000.0) as i64);
    println!("{}", (y * 1000000000.0) as i64);
}
