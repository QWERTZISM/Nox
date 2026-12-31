// SPDX-License-Identifier: MIT
// Matched twin of tests/bench/text_string.nx: strings.Builder
// amortized append 6000x"abcdefgh", then byte scan; 2 rounds.
package main

import (
	"fmt"
	"strings"
)

func buildScan() int64 {
	var b strings.Builder
	for i := 0; i < 6000; i++ {
		b.WriteString("abcdefgh")
	}
	s := b.String()
	n := int64(len(s))
	var count, sum int64
	for j := 0; j < len(s); j++ {
		c := int64(s[j])
		if c == 99 {
			count++
		}
		sum += c
	}
	return count*1000000 + sum + n
}
func main() {
	var total int64
	for r := 0; r < 2; r++ {
		total += buildScan()
	}
	fmt.Println(total)
}
