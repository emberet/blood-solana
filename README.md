# Solana for Blood

A library for [Blood](https://blood-lang.org) programs that read Solana and prepare transactions for a wallet to sign.

> **Experimental and unaudited.** Blood is early pre-alpha, its ownership checker has known gaps, and its TLS is unaudited. Don't let money depend on this library alone. It never holds a private key, signs or sends a transaction.

## What it does

| Package | Contents | Network |
|---|---|---|
| `solana` ([`core/`](core/)) | Addresses, base58, derived addresses, token accounts, mints, pump.fun trades, and reading and building transactions | None: `caps: []` |
| `solana.rpc` ([`rpc/`](rpc/)) | Balances, accounts, blockhashes, signatures and landed transactions over JSON-RPC | HTTPS |

It reads and builds **legacy, v0 and v1** transactions. v1 ([SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)) was over 45% of the transactions in the mainnet blocks used for testing on 26 December 2026. A program that asks an RPC server for version 0 at most is refused any block that has one.

## Try it

Needs Blood 0.0.23.

```sh
git clone https://github.com/emberet/blood-solana && cd blood-solana
blood test
blood run examples.token.main -- EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
```

The last command looks up USDC on mainnet.

## Add it to a project

Blood has no central registry, so point at this repository in `package.blood`. The grants are what Blood's own `http` package needs. Leave out `solana.rpc`, `http` and the grants if you don't use the network. Then run `blood pkg lock`.

```blood
deps: [
    Dep { name: "solana", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.1.0", path: "core" }, caps: [] }
    Dep { name: "solana.rpc", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.1.0", path: "rpc" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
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

## Read from the network

Calls need `http.Client`. Provide `solana.rpc.Host` in `main`, and `http.Client.Stub` in tests. [`examples/token.blood`](examples/token.blood) is a whole program, and [`rpc/rpc_tests.blood`](rpc/rpc_tests.blood) shows the stub.

`solana.rpc.Host` prefers IPv4. Blood 0.0.23 refuses to connect on networks that reach IPv4 servers through `64:ff9b::` addresses, because it takes them for private ones.

## How it was checked

[`tools/compare.py`](tools/compare.py) compares every field with Solana's own Rust code, through [solders](https://github.com/kevinheavey/solders):

- **Real transactions:** 1,444 from four mainnet blocks, with no differences. Each one also turns back into the same bytes.
- **Damaged transactions:** two runs of 20,000. The two never disagreed on contents, and this library never accepted one that solders refused. It refuses about 10% that solders accepts, nearly all for leftover bytes.

The tests also compare built messages, derived addresses, token accounts and mints with solders. The test data comes from the scripts in [`tools/`](tools/).

## Not here yet

- WebSocket and Yellowstone gRPC streams
- Address lookup tables when building (reading them works)
- Token-2022 extensions
- Signing and sending

## License

[MIT](LICENSE). An independent project, not made or endorsed by Anomaly or the Solana Foundation.
