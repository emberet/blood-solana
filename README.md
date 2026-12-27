# Solana for Blood

A library for [Blood](https://blood-lang.org) programs that read Solana and prepare transactions for a wallet to sign.

> **Experimental and unaudited.** Blood is early pre-alpha, its ownership checker has known gaps, and its TLS is unaudited. Don't let money depend on this library alone. It never holds a private key, signs or sends a transaction.

## What it does

| Package | Contents | Network |
|---|---|---|
| `solana` ([`core/`](core/)) | Addresses, base58, derived addresses, token accounts, mints, Token-2022 extensions, trades, and reading and building transactions | None: `caps: []` |
| `solana.rpc` ([`rpc/`](rpc/)) | Balances, accounts, wallets, trades, blockhashes, signatures and landed transactions over JSON-RPC, trying transactions before signing, and live streams that can mend themselves | HTTPS and WebSocket |

It reads and builds **legacy, v0 and v1** transactions, with address lookup tables in v0. v1 ([SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)) was over 45% of the transactions in the mainnet blocks used for testing on 26 December 2026. A program that asks an RPC server for version 0 at most is refused any block that has one.

## Try it

Needs Blood 0.0.23.

```sh
git clone https://github.com/emberet/blood-solana && cd blood-solana
blood test
blood run examples.token.main -- EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
blood run examples.watch.main -- 20 10
```

The last two look up USDC on mainnet, and print up to 20 pump.fun trades as they happen, for at most 10 seconds. [`examples/`](examples/) has more: `trades`, `wallet`, `simulate` and `follow`.

## Add it to a project

Blood has no central registry, so point at this repository in `package.blood`. The grants are what Blood's own `http` package needs. Leave out `solana.rpc`, `http` and the grants if you don't use the network. Then run `blood pkg lock`.

```blood
deps: [
    Dep { name: "solana", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.3.1", path: "core" }, caps: [] }
    Dep { name: "solana.rpc", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.3.1", path: "rpc" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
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

## Read trades

One record for every venue: pump.fun, PumpSwap, Raydium (AMM v4, CPMM, CLMM and LaunchLab) and Jupiter. It has the pool, the trader, both tokens with exact amounts, the fees, the slot and the signature.

```blood
fn show_trades(server: solana.rpc.Endpoint, signature: solana.Signature) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for t in server.trades(signature)? ?? [] {
        std.sys.Stdio.write_out("${t.venue}: ${t.trader} paid ${t.amount_in} of ${t.token_in} for ${t.amount_out} of ${t.token_out}\n")?
    }
}
```

- **A route counts once**, from its first token to its last, for Jupiter and for PumpSwap's `multi_hop_swap`. Other apps' routes are listed as the separate trades they make.
- **Amounts are what the trader paid and got**, all fees included. They come from the token transfers that ran, not from what a venue says.
- **A trade that cannot be read for sure is left out.** So an empty list can also mean a kind of trade this library does not know.
- **Fees are what the venue states, and what a token kept for itself.** Some Token-2022 tokens keep a part of every transfer. That part is listed as `.Token`, for the trader's two tokens, if the balances can tell how much it was.
- An empty fee list does not mean free: AMM v4 and CLMM do not state their pool fee.

To read a saved reply without a network, use `solana.rpc.read_receipt` and `solana.Receipt.trades`.

## List a wallet

```blood
fn show_wallet(server: solana.rpc.Endpoint, wallet: solana.Pubkey) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for h in server.holdings(wallet)? {
        std.sys.Stdio.write_out("${h.amount} of ${h.mint}, with ${h.decimals} decimals\n")?
    }
}
```

It covers both token programs. SOL itself is `Endpoint.balance`. A wallet with more than about 20,000 token accounts is too much for one reply, and gives an error.

## Token-2022

`solana.Mint.extensions` reads a mint's transfer fee, transfer hook, permanent delegate, frozen by default, non-transferable and metadata, and `solana.TokenAccount.extensions` the fees kept in an account. Extensions they do not read are listed by number in `unknown`. This gives what arrives of a transfer:

```blood
fn arrives(server: solana.rpc.Endpoint, mint: solana.Pubkey, amount: u64) -> Option<u64> needs { http.Client } fails { solana.rpc.Error } {
    let account = server.account(mint)?
    if account is .Some(a) && a.owner == solana.ids.TOKEN_2022 && solana.Mint.extensions(a.data) is .Some(x) {
        return if x.transfer_fee is .Some(fee) { .Some(fee.received(amount, server.epoch()?)) } else { .Some(amount) }
    }
    .None
}
```

## Try it before signing

`Endpoint.simulate` runs an unsigned transaction on a server and gives its logs, the compute units it used and why it would fail. Nothing is signed or sent. This gives a compute limit and a priority fee for `solana.instructions.compute_unit_limit` and `compute_unit_price`:

```blood
fn what_to_pay(server: solana.rpc.Endpoint, message: solana.Message) -> Option<(u32, u64)> needs { http.Client } fails { solana.rpc.Error, solana.BuildError } {
    let writes = message.writable_keys([]) ?? []
    let result = server.simulate(solana.Transaction.unsigned(message.clone())?)?
    if result.suggested_limit() is .Some(limit) { .Some((limit, server.priority_fees(writes)?.middle)) } else { .None }
}
```

Solana's servers know only the lowest fee that got into each block, which is often 0. So the fee is a place to start, not a promise.

## Read from the network

Calls need `http.Client`. Provide `solana.rpc.Host` in `main`, and `http.Client.Stub` in tests. [`examples/token.blood`](examples/token.blood) is a whole program, and [`rpc/rpc_tests.blood`](rpc/rpc_tests.blood) shows the stub.

`solana.rpc.Host` prefers IPv4. Blood 0.0.23 refuses to connect on networks that reach IPv4 servers through `64:ff9b::` addresses, because it takes them for private ones.

## Follow the chain live

[`examples/watch.blood`](examples/watch.blood) is a whole program. `Stream.open` connects, `subscribe_account`, `subscribe_logs`, `subscribe_signature` and `subscribe_slots` choose what to follow, and `next` gives one event at a time.

- **Events can be missed.** Solana sends each one once. A `Stream` never reconnects on its own, so read the state again after opening another, or use a `HealingStream`.
- **Set a limit on memory.** A hostile server can make a stream use about eight times `max_message_bytes`, and on macOS the process can grow further. The default, 16 MiB, fits the largest account. Use 1 MiB if you don't follow accounts over 750 KB.

`HealingStream` follows the same things and mends itself. After a drop it connects again, waiting longer each time, and fetches what it missed:

```blood
fn follow(server: solana.rpc.Endpoint, address: solana.Pubkey) needs { solana.rpc.Healers, std.sys.Stdio } fails { solana.rpc.StreamError, solana.rpc.HealingError } {
    let stream = solana.rpc.HealingStream.open(server, solana.rpc.StreamOptions {}, solana.rpc.Healing {})?
    defer stream.close()
    let _ = stream.subscribe_logs(address)?
    while stream.next(http.read_deadline(std.sys.Clock.now(), 60_000))? is .Some(x) {
        match x {
            .Event { what: .Logs(t), .. } => std.sys.Stdio.eprintln("${t.signature}")
            .Gap { .. } => std.sys.Stdio.eprintln("something was missed")
            _ => ()
        }
    }
}
```

Transactions come in order, and none comes twice. What it cannot fetch is a `Gap` with the reason: Solana does not keep missed slots, or what an account was between two moments. Each missed transaction takes a request, so a busy address needs a provider's server and not the free public one.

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

These were measured for 0.2.0. 0.3.0 is as fast, and 0.3.1 did not change any of this code. If you derive many addresses, use Rust for that part. JavaScript's `@solana/kit`, `@solana/web3.js` and `bs58` were slower in every operation they were measured in. Go libraries were not measured. [`bench/`](bench/) has the programs and the rules.

## How it was checked

[`tools/compare.py`](tools/compare.py) compares every field with Solana's own Rust code, through [solders](https://github.com/kevinheavey/solders):

- **Real transactions:** 1,444 from four mainnet blocks, with no differences. Each one also turns back into the same bytes.
- **Damaged transactions:** two runs of 20,000. The two never disagreed on contents, and this library never accepted one that solders refused. It refuses about 10% that solders accepts, nearly all for leftover bytes.

- **Trades:** 785 in 1,920 mainnet transactions, with [`tools/trade_check.py`](tools/trade_check.py). It replays every movement of tokens and SOL, proves the replay against the balances the chain recorded, and then finds each trade in it. 222 of them, at least 20 for each venue, are in [`testdata/trades`](testdata/trades/) for the tests.
- **The same 222 trades against [Helius](https://www.helius.dev)**, an outside service, with [`tools/trade_indexer.py`](tools/trade_indexer.py). 217 agree: the amounts are equal, or differ by exactly the fees listed here. For 3 of those the tool adds the second part of a pump.fun buy, which Helius leaves out. The other 5 are `multi_hop_swap`s, which Helius does not list, so only the balances prove them. Helius does not confirm which pool was used or how the fees were divided.
- **Token-2022:** 401 mainnet mints and 120 made-up mints and accounts read the same as Token-2022's own Rust code, and 564 fees come to the same.
- **Healing streams:** 1,000 pretend chains with random drops, refusals and failed requests. Every transaction came exactly once.

The tests also compare built messages, lookup tables, derived addresses, token accounts and mints with solders. The test data comes from the scripts in [`tools/`](tools/).

## Not here yet

- Fast address derivation (see [Speed](#speed))
- Yellowstone gRPC streams
- Token-2022's confidential transfers, and the scaled amounts that some tokens ask apps to show
- Trades on other venues, such as Orca and Meteora, except inside a Jupiter route
- Signing and sending, which are left out on purpose

## Changes in 0.3.1

- A trade's fees now have what a token kept for itself on every venue. Before, only CPMM and CLMM trades had it. No amount changed.
- The trades were compared with an outside service.

## Changes in 0.3.0

- New: trades from PumpSwap, Raydium and Jupiter, `Endpoint.holdings`, Token-2022 extensions and fees, `Endpoint.simulate` and `Endpoint.priority_fees`, and `HealingStream`.
- Everything from 0.2.0 works as it did.

## Changes in 0.2.0

- New: live streams, building with lookup tables, and `TransactionView` for reading without copying.
- `BuildError` has a new case, `TableTooLong`. A `match` that lists every case needs an arm for it.

## License

[MIT](LICENSE). An independent project, not made or endorsed by Anomaly or the Solana Foundation.
