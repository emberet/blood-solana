# Benchmark

Eleven operations, one set of real mainnet data, the same work on every side.

| Operation | What is timed |
|---|---|
| `encode32`, `encode64` | An address or signature to base58 text in the caller's buffer |
| `string32` | An address to an owned string |
| `decode32`, `decode64` | Base58 text to an address or signature, with all checks |
| `on_curve` | Is an address a point on Ed25519? |
| `find_ata` | Find an associated token address and its bump |
| `tx_view` | Check a transaction's structure in place and look at every instruction |
| `tx_parse` | Read a transaction into an owned value |
| `tx_write` | Write an owned transaction to bytes |
| `msg_build` | Number the accounts of a real transaction's instructions and make a v0 message |

**Rules.** One thread, one item at a time, no results kept between items, and nothing tuned to this data. Rust is built with `opt-level=3`, fat LTO, one codegen unit and `target-cpu=native`. Each program first prints a hash of all its outputs, and `run.py` stops if they differ. `run.py` explains what counts as a win.

```sh
python3 bench/corpus.py FOLDER_WITH_MAINNET_JSON /tmp/corpus
blood build bench.main -o /tmp/bench-blood --release --lto thin
(cd bench/rust && RUSTFLAGS="-C target-cpu=native" cargo build --release --target-dir /tmp/rivals)
python3 bench/run.py /tmp/corpus --blood /tmp/bench-blood --rust /tmp/rivals/release/rivals
```
