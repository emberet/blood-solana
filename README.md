# Solana for Blood

A library for [Blood](https://blood-lang.org) programs that read Solana and prepare transactions for a wallet to sign.

> **Experimental and unaudited.** Blood is early pre-alpha, its ownership checker has known gaps, and its TLS is unaudited. Don't let money depend on this library alone. It never holds a private key, signs or sends a transaction.

## What it does

| Package | Contents | Network |
|---|---|---|
| `solana` ([`core/`](core/)) | Addresses, base58, derived addresses, token accounts, mints, pump.fun trades, and reading and building transactions | None: `caps: []` |
| `solana.rpc` ([`rpc/`](rpc/)) | Balances, accounts, blockhashes, signatures and landed transactions over JSON-RPC, and live streams of accounts, logs, signatures and slots | HTTPS and WebSocket |

It reads and builds **legacy, v0 and v1** transactions, with address lookup tables in v0. v1 ([SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)) was over 45% of the transactions in the mainnet blocks used for testing on 26 December 2026. A program that asks an RPC server for version 0 at most is refused any block that has one.

## Try it

Needs Blood 0.0.23.

```sh
git clone https://github.com/emberet/blood-solana && cd blood-solana
blood test
blood run examples.token.main -- EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
blood run examples.watch.main -- 20 10
```

The last two look up USDC on mainnet, and print up to 20 pump.fun trades as they happen, for at most 10 seconds.

## Add it to a project

Blood has no central registry, so point at this repository in `package.blood`. The grants are what Blood's own `http` package needs. Leave out `solana.rpc`, `http` and the grants if you don't use the network. Then run `blood pkg lock`.

```blood
deps: [
    Dep { name: "solana", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.2.0", path: "core" }, caps: [] }
    Dep { name: "solana.rpc", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.2.0", path: "rpc" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
]
grants: [
    Grant { via: ["http", "schedule"], caps: [.Clock] }
    Grant { via: ["http", "tls"], caps: [.Fs] }
    Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
]
```

## Prepare a transfer

```blood
fn send_sol(from: solana.Pubkey, to: solana.Pubkey, blockhash: solana.Pubkey) -> str fails { solana.BuildError } {
    let message = solana.Message.build(from, [solana.instructions.transfer(from, to, 1_000_000)], blockhash)?
    solana.Transaction.unsigned(move message)?.to_base64()
}
```

The result has a blank signature, in the base64 form wallets take.

To fit more accounts, read a lookup table with `solana.LookupTable.parse` and build with `solana.Message.build_with_tables`.

## Read from the network

Calls need `http.Client`. Provide `solana.rpc.Host` in `main`, and `http.Client.Stub` in tests. [`examples/token.blood`](examples/token.blood) is a whole program, and [`rpc/rpc_tests.blood`](rpc/rpc_tests.blood) shows the stub.

`solana.rpc.Host` prefers IPv4. Blood 0.0.23 refuses to connect on networks that reach IPv4 servers through `64:ff9b::` addresses, because it takes them for private ones.

## Follow the chain live

[`examples/watch.blood`](examples/watch.blood) is a whole program. `Stream.open` connects, `subscribe_account`, `subscribe_logs`, `subscribe_signature` and `subscribe_slots` choose what to follow, and `next` gives one event at a time.

- **Events can be missed.** Solana sends each one once. A stream never reconnects on its own, so read the state again after opening another.
- **Set a limit on memory.** A hostile server can make a stream use about eight times `max_message_bytes`, and on macOS the process can grow further. The default, 16 MiB, fits the largest account. Use 1 MiB if you don't follow accounts over 750 KB.

## Speed

Middle times in nanoseconds on an Apple M4, one thread, on real mainnet data. Every library gave the same output. The Rust rival is the fastest of those measured.

| Operation | This library | Fastest Rust | |
|---|---:|---:|---|
| Address to base58 | 11.9 | 38.4 (five8) | 3.2 times faster |
| Address to an owned string | 20.3 | 65.4 (solana-address) | 3.2 times faster |
| Base58 to address | 8.0 | 34.1 (solana-address) | 4.3 times faster |
| Signature to base58 | 25.0 | 86.3 (five8) | 3.4 times faster |
| Base58 to signature | 16.8 | 100.4 (five8) | 6.0 times faster |
| Read a transaction in place | 15.1 | 24.6 (agave-transaction-view) | 1.6 times faster |
| Read a transaction into an owned value | 115 | 227 (solana-transaction) | 2.0 times faster |
| Write a transaction | 56.7 | 92.5 (solana-transaction) | 1.6 times faster |
| Build a v0 message | 242 | 2,957 (solana-message) | 12 times faster |
| **Is an address on the curve?** | 48,506 | 466 (solana-address) | **104 times slower** |
| **Find a token account's address** | 97,923 | 1,110 (solana-address) | **88 times slower** |

If you derive many addresses, use Rust for that part. JavaScript's `@solana/kit`, `@solana/web3.js` and `bs58` were slower in every operation they were measured in. Go libraries were not measured. [`bench/`](bench/) has the programs and the rules.

## How it was checked

[`tools/compare.py`](tools/compare.py) compares every field with Solana's own Rust code, through [solders](https://github.com/kevinheavey/solders):

- **Real transactions:** 1,444 from four mainnet blocks, with no differences. Each one also turns back into the same bytes.
- **Damaged transactions:** two runs of 20,000. The two never disagreed on contents, and this library never accepted one that solders refused. It refuses about 10% that solders accepts, nearly all for leftover bytes.

The tests also compare built messages, lookup tables, derived addresses, token accounts and mints with solders. The test data comes from the scripts in [`tools/`](tools/).

## Not here yet

- Fast address derivation (see [Speed](#speed))
- Yellowstone gRPC streams
- Token-2022 extensions
- Signing and sending

## Changes in 0.2.0

- New: live streams, building with lookup tables, and `TransactionView` for reading without copying.
- `BuildError` has a new case, `TableTooLong`. A `match` that lists every case needs an arm for it.

## License

[MIT](LICENSE). An independent project, not made or endorsed by Anomaly or the Solana Foundation.
