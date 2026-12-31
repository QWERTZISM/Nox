// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/float_loop.nx (float64, same recurrence).
package main

import "fmt"

func main() {
	x := 1.0
	y := 2.0
	var i int64
	for i < 50000000 {
		x = x*0.75 + y*0.25
		y = y*0.625 + x*0.375
		i++
	}
	fmt.Println(int64(x * 1000000000.0))
	fmt.Println(int64(y * 1000000000.0))
}
