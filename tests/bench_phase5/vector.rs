// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/vector.nx: grow-from-empty Vec push
// 10M i64, then index-sum; 4 rounds. Rust growth doubles capacity.
fn build_sum() -> i64 {
    let mut values: Vec<i64> = Vec::new();
    let mut i: i64 = 0;
    while i < 10_000_000 {
        values.push(i);
        i += 1;
    }
    let mut total: i64 = 0;
    let mut j: usize = 0;
    while j < 10_000_000 {
        total += values[j];
        j += 1;
    }
    total + values.len() as i64
}
fn main() {
    let mut total: i64 = 0;
    for _ in 0..4 {
        total += build_sum();
    }
    println!("{}", total);
}
