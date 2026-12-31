// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/map.nx: 200k inserts into a map
// reserved to 524288, then 100x200k lookups. Representation
// difference: std HashMap with default SipHash hasher vs the Nox
// builtin hashmap / C open-addressing table.
use std::collections::HashMap;
fn main() {
    let mut m: HashMap<i64, i64> = HashMap::with_capacity(524288);
    let mut i: i64 = 0;
    while i < 200_000 {
        m.insert((i * 2654435761) & 4294967295, i);
        i += 1;
    }
    let mut total: i64 = 0;
    let mut r: i64 = 0;
    while r < 100 {
        let mut j: i64 = 0;
        while j < 200_000 {
            total += *m.get(&((j * 2654435761) & 4294967295)).unwrap_or(&-1);
            j += 1;
        }
        r += 1;
    }
    println!("{}", total);
}
