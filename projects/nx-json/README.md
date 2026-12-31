# nx-json — jq-subset filter (item 13 tranche C)

Dogfoods `std/nx/json.nx`.

```sh
(cd projects/nx-json && ../../nx build)
echo '{"a":[1,2]}' | ./projects/nx-json/build/nx-json '.a[]'
./projects/nx-json/build/nx-json [-rce] FILTER [FILE]
```

Supported: `.`, `.field`, `.a.b`, `.["field"]`, `.[0]`, `.[-1]`,
`.a[2]`, `.[]`, `.a[]`, `length`, `keys`, `type`, and `A | B`
pipes. Not full jq: no arithmetic, construction, functions,
variables, `..`, `?`, or interpolation. One JSON value per input
(no value stream). `-r` raw strings, `-c` compact (default
2-space pretty), `-e` exit 1 on false/null last output.
Exit 0 ok / 1 `-e` / 2 usage / 3 input / 5 filter error.
