# For coding agents

blood-solana reads Solana and prepares unsigned transactions, in [Blood](https://blood-lang.org).

## Which package does what

| Folder | Package | What belongs there |
|---|---|---|
| `core/` | `solana` | Everything without a network: addresses, transactions, receipts, trades, profit, Token-2022. `caps: []`. |
| `rpc/` | `solana.rpc` | JSON-RPC over HTTPS, WebSocket streams, wallet history |
| `yellowstone/` | `solana.yellowstone` | Yellowstone gRPC streams |
| `examples/` | `examples` | One small program for each job |
| `report/` | `report` | The wallet report as CSV files |
| `coin/` | `coin` | The coin check: a page that tells what can be done to a coin. See its README |
| `starter/` | none of this workspace | A project to copy. It names a published version, so check it with `tools/starter_check.sh` |
| `bench/` | `bench` | The benchmark and its rivals |
| `tools/` | Python and Rust | Second opinions: each compares the library with another source |

If you only use the library: `blood show solana.Receipt --docs` prints a type with its notes, and `blood map 'solana.*' --docs` everything. Amounts are whole numbers in the smallest unit unless a comment says otherwise.

## Rules

- Never hold a private key, and never sign or send.
- `core/` stays free of network access.
- Don't break public functions. Don't add cases to public enums, or fields to public structs that users build. Add functions and types.
- Take program addresses and layouts from official sources, and name the source.
- Everything from a network is untrusted. Never crash on it and never guess: leave out or flag what can't be read.
- Tests use no network. Real replies are in `testdata/`.
- No keys, private addresses or local paths in the repository.
- Leave address derivation (`core/curve.blood`, `core/pda.blood`) as it is.

## Before you finish

`workspace.blood` names the Blood version. The language is new, so read `blood guide` and `blood guide traps` first.

```sh
blood check
blood test
```

For a change to how transactions or trades are read, also run `tools/compare.py` or `tools/trade_check.py` on new mainnet data. For the starter, run `sh tools/starter_check.sh`. For speed, see `bench/README.md`.
