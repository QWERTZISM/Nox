// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/int_loop.nx (int64, same recurrence).
package main

import "fmt"

func main() {
	var x int64 = 123456789
	var i int64
	for i < 200000000 {
		x = (((x ^ (x >> 13)) * 1103515245) + 12345 + i) & 2147483647
		i++
	}
	fmt.Println(x)
}
