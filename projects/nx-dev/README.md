# nx-dev — unified dev utility (item 13 tranche D)

Dogfoods `std/nx/subprocess.nx` (argv-only spawn, never a shell).

```sh
(cd projects/nx-dev && ../../nx build)
./projects/nx-dev/build/nx-dev check|test|fmt|build|run [args...]
./projects/nx-dev/build/nx-dev bench [--runs N] [--warmup N]
    [FILE] [-- program-args...]
./projects/nx-dev/build/nx-dev version
```

check/test/fmt/build/run delegate verbatim to `./nx` in the
current directory (`NX_DEV_NX` overrides); `fmt` defaults to
`./...`. Without `./nx`, `check` falls back to
`./nxc-self check FILE` (nx flags dropped, labelled) and the
other verbs report that they need `./nx`. `bench` builds FILE
(default `main.nx`) with `./nxc-self -O2` (`NX_DEV_NXC`
overrides) into `build/nx-dev-bench` and reports build time
plus min/median/mean run time over the measured runs; program
output is captured and discarded (byte count reported), a
non-zero program exit fails the bench. Child stdout/stderr are
captured and replayed (interleaving not preserved); child
stdin is empty. Exit codes: the child's for delegated verbs,
127 spawn failure, 2 usage/missing tool, 1 failed bench run.
