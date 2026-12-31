# CFG and IR

Structured CFG built during lowering (branches, switch, loops, break/continue/return edges); `nxc-self cfg file.nx` dumps it. IR emission is text LLVM IR with checked arithmetic intrinsics (sadd.with.overflow), bounds checks, tail markers; accumulator recursion transform in frontend+seed. Interactive: cfg-explorer.html, pipeline.html.
