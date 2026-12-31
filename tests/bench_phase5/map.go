// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/map.nx: 200k inserts into a map
// hinted to 524288, then 100x200k lookups. Representation
// difference: Go runtime map (incremental growth, runtime hash).
package main

import "fmt"

func main() {
	m := make(map[int64]int64, 524288)
	var i int64
	for i < 200000 {
		m[(i*2654435761)&4294967295] = i
		i++
	}
	var total int64
	for r := 0; r < 100; r++ {
		var j int64
		for j < 200000 {
			v, ok := m[(j*2654435761)&4294967295]
			if !ok {
				v = -1
			}
			total += v
			j++
		}
	}
	fmt.Println(total)
}
