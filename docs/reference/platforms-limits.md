# Platforms and limits

Not stable/1.0. Native Windows/macOS smoke owed; trusted-input only; guard budgets can reject legit sources (>524k tokens, >2,048 bindings/body, >8,192 enums/interfaces, 1 MiB combined source, 64 modules); no closures/async/GC; safety not Rust-class overall (no Send/Sync type proof, trap=process death, trusted-length edge, seed divergences, zero external users). Upgrade window 0.48+.
