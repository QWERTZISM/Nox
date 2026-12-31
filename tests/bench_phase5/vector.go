// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/vector.nx: grow-from-empty append
// 10M int64, then index-sum; 4 rounds. Go growth ~doubles capacity.
package main

import "fmt"

func buildSum() int64 {
	values := make([]int64, 0)
	var i int64
	for i < 10000000 {
		values = append(values, i)
		i++
	}
	var total int64
	for j := 0; j < 10000000; j++ {
		total += values[j]
	}
	return total + int64(len(values))
}
func main() {
	var total int64
	for r := 0; r < 4; r++ {
		total += buildSum()
	}
	fmt.Println(total)
}
