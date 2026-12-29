# Solana for Blood

A library for [Blood](https://blood-lang.org) programs that read Solana and prepare transactions for a wallet to sign.

> **Experimental and unaudited.** Blood is early pre-alpha, its ownership checker has known gaps, and its TLS is unaudited. Don't let money depend on this library alone. It never holds a private key, signs or sends a transaction.

## What it does

| Package | Contents | Network |
|---|---|---|
| `solana` ([`core/`](core/)) | Addresses, base58, derived addresses, token accounts, mints, Token-2022 extensions, trades, profit for each token, and reading and building transactions | None: `caps: []` |
| `solana.rpc` ([`rpc/`](rpc/)) | Balances, accounts, wallets and their whole history, trades, blockhashes, signatures and landed transactions over JSON-RPC, trying transactions before signing, live streams that can mend themselves, and new pump.fun coins | HTTPS and WebSocket |
| `solana.yellowstone` ([`yellowstone/`](yellowstone/)) | Whole transactions, accounts and slots as they happen, from a provider's Yellowstone gRPC server | gRPC over TLS |

It reads and builds **legacy, v0 and v1** transactions, with address lookup tables in v0. v1 ([SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)) was over 45% of the transactions in the mainnet blocks used for testing on 26 December 2026. A program that asks an RPC server for version 0 at most is refused any block that has one.

## Try it

Needs Blood 0.0.26. Newer ones may need changes here first: Blood breaks things between versions.

```sh
git clone https://github.com/emberet/blood-solana && cd blood-solana
blood test
blood run examples.token.main -- EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
blood run examples.watch.main -- 20 10
```

The last two look up USDC on mainnet, and print up to 20 pump.fun trades as they happen, for at most 10 seconds. [`examples/`](examples/) has more: `trades`, `wallet`, `known`, `history`, `profit`, `coins`, `simulate`, `follow` and `yellowstone`.

## Make a wallet report

[`report/`](report/) is a program that writes a wallet's trades and profit as files for a spreadsheet:

```sh
blood run report.main -- WALLET FOLDER
```

- **`trades.csv`** has a line for each trade, with the time in UTC, both tokens and amounts, the exchange, the fees and the signature. **`profit.csv`** has a line for each token. **`not_included.csv`** has everything that could not be read or is in no profit, with the reason.
- **It can be stopped.** Run it again with the same folder and it goes on. After it has finished, that adds what is new. No report is written for a history that is not complete.
- **It runs on your computer** and sends the wallet's address to one server: Solana's own, or the one in `SOLANA_RPC_URL`. It never asks for a private key or recovery words.
- Amounts are exact, but a spreadsheet can round long numbers when it shows them. Fees of failed transactions are not counted. **This is arithmetic, not tax advice.**

[`report/sample/`](report/sample/) has the files for a made-up wallet. `--average` uses the average cost and not first in, first out, and `--quick` is for [Helius](#read-a-wallets-history).

## Add it to a project

Blood has no central registry, so point at this repository in `package.blood`. The grants are what Blood's own `http` package needs. Leave out `solana.rpc`, `http` and the grants if you don't use the network. Then run `blood pkg lock`.

```blood
deps: [
    Dep { name: "solana", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.5.0", path: "core" }, caps: [] }
    Dep { name: "solana.rpc", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.5.0", path: "rpc" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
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

**For new code, use v1:** `solana.Message.build_v1` takes the fee and the limits as settings, needs no lookup tables, and has room for 4,096 bytes. Solana has [a proposal to remove v0](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0741-remove-transaction-v0.md). v0 and legacy stay here.

A v1 message may have 64 accounts. [SIMD-0596](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0596-increase-txv1-account-lock-limit-to-96.md) raises that to 96, but was not on yet on mainnet on 29 December 2026. When it is, give `solana.V1_ACCOUNTS_SIMD_0596` to `Message.build_v1_up_to`. To fit more accounts into v0, read a lookup table with `solana.LookupTable.parse` and build with `solana.Message.build_with_tables`.

## Read trades

One record for every venue: pump.fun, PumpSwap, Raydium (AMM v4, CPMM, CLMM and LaunchLab), Orca Whirlpools, Meteora (DLMM, DLMM Pro, DAMM v1, DAMM v2 and its launch curve DBC) and Jupiter. It has the pool, the trader, both tokens with exact amounts, the fees, the slot and the signature.

```blood
fn show_trades(server: solana.rpc.Endpoint, signature: solana.Signature) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for t in server.trades(signature)? ?? [] {
        std.sys.Stdio.write_out("${t.venue}: ${t.trader} paid ${t.amount_in} of ${t.token_in} for ${t.amount_out} of ${t.token_out}\n")?
    }
}
```

- **A route counts once**, from its first token to its last, for Jupiter, PumpSwap's `multi_hop_swap` and Orca's `two_hop_swap`. Other apps' routes are listed as the separate trades they make.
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

**Not every server can do this.** It needs `getTokenAccountsByOwner`, which Solana's own server software [drops in version 5.0](https://github.com/anza-xyz/agave/blob/master/CHANGELOG.md). On a server without it, the error names the method, and `Error.is_missing_method` is true. Then use a provider that still has it, or ask for tokens you know, which works everywhere:

```blood
fn show_known(server: solana.rpc.Endpoint, wallet: solana.Pubkey) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for h in server.holdings_of(wallet, [solana.ids.USDC, solana.ids.USDT])? {
        std.sys.Stdio.write_out("${h.amount} of ${h.mint}\n")?
    }
}
```

`holdings_of` looks only at the wallet's standard account for each token. It misses what is in any other token account, so it never shows that a wallet holds nothing else.

## Read a wallet's history

`WalletHistory` finds every transaction of a wallet, also those that mention only one of its token accounts, and gives its trades in order, each once.

```blood
fn show_history(server: solana.rpc.Endpoint, wallet: solana.Pubkey) needs { http.Client, std.sys.Clock, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    let h = solana.rpc.WalletHistory.new(wallet)
    h.read(server, solana.rpc.HistoryOptions {})?
    for t in h.trades() {
        std.sys.Stdio.write_out("${t.venue}: ${t.amount_in} of ${t.token_in} for ${t.amount_out} of ${t.token_out}\n")?
    }
    std.sys.Stdio.write_out("${h.unread().len()} things could not be read\n")?
}
```

It can stop and go on: `save` gives text that `load` reads, and `refresh` looks for what is new and tries again what could not be read. [`examples/history.blood`](examples/history.blood) does that, and writes a CSV file with the time, venue, tokens, amounts, fees and signature:

```sh
blood run examples.history.main -- WALLET trades.csv progress.txt
```

- **It takes time.** Each transaction is one request, and Solana's free server answers about one a second. It waits when the server says there are too many. A provider's server is faster: put its address in `SOLANA_RPC_URL`.
- **It is quicker on Helius:** with `HistoryOptions { quick: true }`, or `--quick` for the example, it first gets up to 1,000 transactions at a time with Helius's own `getTransactionsForAddress`. That costs [10 credits for each 100](https://www.helius.dev/docs/rpc/gettransactionsforaddress). Then it lists everything as it does without this and reads what is missing, such as token accounts before December 2022, so the result is the same. A wallet with many token accounts gains less, because each still takes a request: one with 394 transactions and about 300 accounts took two minutes. Other servers do not have it.
- **It needs `getTokenAccountsByOwner`**, as [above](#list-a-wallet). On a server without it, it fails at once and never counts as complete.
- **`unread` tells what is missing:** transactions that the server does not have, stretches where a token account changed in between, and exchanges by means that this library does not read.
- **Trades that an app makes from its own account** count as the wallet's if one instruction shows what the wallet gave and got. Otherwise they are in `unread`.
- Before December 2022, servers do not say who owned a token account, so older history is not complete. A wallet with more than about 30,000 token accounts gives an error.

## Work out profit

`solana.profit` takes that history and gives, for each token, what was paid and got, the profit on what was sold, and what is held and had cost.

```blood
fn show_profit(h: solana.rpc.WalletHistory) needs { std.sys.Stdio } fails { std.sys.IoError } {
    let .Some(report) = solana.profit(h.activity(), solana.ProfitOptions {}) else { return }
    for t in report.tokens {
        for r in t.results {
            std.sys.Stdio.write_out("${t.mint}: ${r.realised()} of ${r.money}, and ${r.held} still held\n")?
        }
        if t.flags.len() > 0 { std.sys.Stdio.write_out("${t.mint}: ${t.flags.len()} things that are in no profit\n")? }
    }
}
```

- **Whole numbers only**, first in first out, or `method: .AverageCost`. No unit and no lamport is lost to rounding.
- **SOL is the money.** Trades for USDC and USDT are kept apart, unless you give their price in SOL with `prices`.
- **Nothing is guessed.** Tokens that came or left without a trade, or were paid for with another token, are flagged, and are in no profit.
- The network's fees are a total of their own, without those of failed transactions. This is arithmetic, not tax advice.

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

`solana.rpc.Host` prefers IPv4. Blood 0.0.26 refuses to connect on networks that reach IPv4 servers through `64:ff9b::` addresses, because it takes them for private ones.

**Answers are final by default.** `Endpoint` asks for `.Finalized`, which cannot be undone. On mainnet that came 0.04 seconds after `.Confirmed` (the middle of 211 slots on 29 December 2026). For `.Confirmed`, write `Endpoint { commitment: .Confirmed, ..Endpoint.new(url) }`.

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

A server can also leave something out on a stream that looks fine. With `Healing { check_every_ms: 30_000 }` the stream compares what came with the server's own list, and fetches the rest. Those come late, so after newer ones.

## New coins

`CoinFeed` tells each new pump.fun coin, and each that moves from its curve to a PumpSwap pool, with the mint, the creator, the pool, the slot and the signature.

```blood
fn show_coins(server: solana.rpc.Endpoint) needs { solana.rpc.Healers, std.sys.Stdio } fails { solana.rpc.StreamError, solana.rpc.HealingError, solana.rpc.Error } {
    let feed = solana.rpc.CoinFeed.open(server, solana.rpc.CoinFeedOptions {})?
    defer feed.close()
    while feed.next(http.read_deadline(std.sys.Clock.now(), 60_000))? is .Some(x) {
        match x {
            .Launched { coin, .. } => std.sys.Stdio.eprintln("new: ${coin.mint} by ${coin.creator}")
            .Graduated { coin, .. } => std.sys.Stdio.eprintln("moved: ${coin.mint} to ${coin.pool}")
            .Gap { .. } | .Unread { .. } => std.sys.Stdio.eprintln("some may be missing")
            .Reconnected { .. } => ()
        }
    }
}
```

It follows two quiet addresses and not every trade, so Solana's free server is enough. It mends itself as a `HealingStream` does, and compares with the server's list twice a minute. One that comes late is marked `fetched`. It reads pump.fun's settings only when it opens, so open it again from time to time. A coin's name can be anything, so do not trust it.

## Yellowstone gRPC

`solana.yellowstone` is a package of its own, because it needs Blood's `grpc`. It takes a provider's address and token.

```blood
fn follow_trades(server: solana.yellowstone.GrpcServer, program: solana.Pubkey) needs { solana.yellowstone.Callers, std.sys.Stdio } fails { solana.yellowstone.YellowstoneError } {
    let filters = solana.yellowstone.Filters { transactions: [solana.yellowstone.TransactionFilter { any_of: [program] }] }
    let stream = solana.yellowstone.GrpcStream.open(server, filters, solana.yellowstone.GrpcOptions {})?
    defer stream.close()
    while stream.next(http.read_deadline(std.sys.Clock.now(), 60_000))? is .Some(x) {
        match x {
            .Transaction { receipt, .. } => for t in move receipt.trades() { std.sys.Stdio.eprintln("${t.venue}: ${t.amount_in} of ${t.token_in}") }
            .Gap { first, last } => std.sys.Stdio.eprintln("some may be missing from slot $first to slot $last")
            _ => ()
        }
    }
}
```

- **A drop loses nothing** as long as the server still has it: the stream starts again from a little before where it was, and tells nothing twice. If the server no longer has everything, there is a `Gap` with the slots.
- **It needs a provider** for mainnet, and most charge for it. Helius has a free one for devnet.
- To add it to a project, put these two beside the [other lines](#add-it-to-a-project), one in `deps` and one in `grants`:

```blood
Dep { name: "solana.yellowstone", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.5.0", path: "yellowstone" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
Grant { via: ["solana.yellowstone", "grpc"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
```

## Speed

Middle times in nanoseconds on an Apple M4, one thread, on real mainnet data. Every library gave the same output. The Rust rival is the fastest of those measured.

| Operation | This library | Fastest Rust | |
|---|---:|---:|---|
| Address to base58 | 12.3 | 39.6 (five8) | 3.2 times faster |
| Address to an owned string | 24.1 | 66.7 (solana-address) | 2.7 times faster |
| Base58 to address | 23.0 | 34.7 (solana-address) | 1.5 times faster |
| Signature to base58 | 25.4 | 90.4 (five8) | 3.6 times faster |
| Base58 to signature | 25.7 | 101.9 (five8) | 4.0 times faster |
| Read a transaction in place | 20.7 | 30.4 (agave-transaction-view) | 1.5 times faster |
| Read a transaction into an owned value | 125 | 239 (solana-transaction) | 1.9 times faster |
| Write a transaction | 55.6 | 99.5 (solana-transaction) | 1.8 times faster |
| Build a v0 message | 241 | 3,235 (solana-message) | 13 times faster |
| **Is an address on the curve?** | 49,933 | 490 (solana-address) | **102 times slower** |
| **Find a token account's address** | 100,300 | 1,159 (solana-address) | **87 times slower** |

These were measured for 0.5.0 with Blood 0.0.26. **Reading base58 depends on the program around it:** the same instructions took between 7 and 35 nanoseconds for an address in different builds. With Blood 0.0.23 it was between 8 and 15. An address to an owned string is about 20% slower than with 0.0.23, because of a change in Blood. If you derive many addresses, use Rust for that part. JavaScript's `@solana/kit`, `@solana/web3.js` and `bs58` were slower in every operation they were measured in, for 0.2.0. Go libraries were not measured. [`bench/`](bench/) has the programs and the rules.

## How it was checked

[`tools/compare.py`](tools/compare.py) compares every field with Solana's own Rust code, through [solders](https://github.com/kevinheavey/solders):

- **Real transactions:** 1,444 from four mainnet blocks, with no differences. Each one also turns back into the same bytes.
- **Damaged transactions:** two runs of 20,000. The two never disagreed on contents, and this library never accepted one that solders refused. It refuses about 10% that solders accepts, nearly all for leftover bytes.

- **Trades:** 785 in 1,920 mainnet transactions, with [`tools/trade_check.py`](tools/trade_check.py). It replays every movement of tokens and SOL, proves the replay against the balances the chain recorded, and then finds each trade in it. 222 of them, at least 20 for each venue, are in [`testdata/trades`](testdata/trades/) for the tests.
- **The same 222 trades against [Helius](https://www.helius.dev)**, an outside service, with [`tools/trade_indexer.py`](tools/trade_indexer.py). 217 agree: the amounts are equal, or differ by exactly the fees listed here. For 3 of those the tool adds the second part of a pump.fun buy, which Helius leaves out. The other 5 are `multi_hop_swap`s, which Helius does not list, so only the balances prove them. Helius does not confirm which pool was used or how the fees were divided.
- **Orca and Meteora:** 969 trades in the same way, at least 55 for each of the six programs, and at least 24 transactions for each are in the tests. Every fee is what the venue's record says when it is read a second time from its published layout. Helius was asked about 41 of them: it agrees on 31, and does not list the other 10, which are DLMM Pro's.
- **Wallet history:** three wallets of 29, 321 and 2,847 transactions, with 824 trades, by [`tools/history_check.py`](tools/history_check.py). It follows each of their 138 token accounts from nothing through every change. 137 end at what the chain says they hold, and one had moved since. `unread` names 3 transactions: two go through venues that are not here, and one pays a taxed token twice into one account.
- **Profit:** the same as a second program, [`tools/profit_check.py`](tools/profit_check.py), on those wallets and on 3,000 made-up histories.
- **New coins:** in two runs of 4 minutes on mainnet, through 13 forced drops, 393 launches and 2 moves came, which is all that the chain has, each once. The ones that did not come live were fetched.
- **Yellowstone:** 183 trades in 144 mainnet transactions, sent by a server that uses the project's own messages, came once each and in order through 6 forced drops, and with a server that failed when asked to go on. Where the server could not go on, every trade that was lost was in a `Gap`: [`tools/yellowstone_check.py`](tools/yellowstone_check.py).
- **Token-2022:** 401 mainnet mints and 120 made-up mints and accounts read the same as Token-2022's own Rust code, and 564 fees come to the same.
- **Healing streams:** 2,000 pretend chains with random drops, refusals, failed requests and news left out. Every transaction came exactly once.

The tests also compare built messages, lookup tables, derived addresses, token accounts and mints with solders. The test data comes from the scripts in [`tools/`](tools/).

**New for 0.5.0**, on 29 December 2026:

- 1,768 transactions from two new mainnet blocks read the same as with Solana's own code.
- 1,325 trades in 1,415 new mainnet transactions, every venue included, went through `tools/trade_check.py`, and it found no wrong trade. For one transaction it could not prove the balances, because a token's tax was collected and the account closed in the same transaction.
- v1 messages with 64, 65 and 96 accounts are built as solders does, and ones with 128 accounts or over 4,096 bytes are read as it writes them.
- **The report:** every number is the same as in a second program, [`tools/report_check.py`](tools/report_check.py), for 500 made-up histories and for two real wallets with 27 and 390 transactions. All 303 token accounts of those two end at what the chain says they hold.
- **The quick history gives the same as the other way** on a pretend server that fails, leaves things out and sends too much. **Against Helius** it was used on two real wallets with 32 and 394 transactions: every transaction, trade and profit was the same as when read the other way from Solana's own server.
- **Yellowstone on Helius's devnet server:** an account that changes in every slot was followed for 106 slots in a row, with none missed or repeated, and a wrong token was refused with a clear error. No trades came there, and it was not tried on mainnet or through a drop on a provider's server.

## Not here yet

- Fast address derivation (see [Speed](#speed))
- Token-2022's confidential transfers, and the scaled amounts that some tokens ask apps to show
- Trades on other venues, except inside a Jupiter route
- Yellowstone's blocks, entries and filters by cuckoo hash
- Signing and sending, which are left out on purpose

## Changes in 0.5.0

- New: the [wallet report](#make-a-wallet-report), `Endpoint.holdings_of`, `HistoryOptions.quick`, `Error.is_missing_method` and `Message.build_v1_up_to`.
- **`Endpoint` and Yellowstone's `Filters` now ask for `.Finalized` by default**, and not `.Confirmed`. Calls that cannot use `.Processed` ask for `.Finalized` too. To keep the old way, set `commitment: .Confirmed`.
- `HistoryOptions` has a new field, `quick`. Code that names every field needs it.
- A server that does not have a method gives an error that names it, with the code -32601. That includes one that Solana's public server has shut off, which it says with HTTP 429. A wallet history then stops at once and does not try again.
- Needs Blood 0.0.26.
- Histories saved by 0.4.0 still open. One that was read with `quick` does not open in 0.4.0.

## Changes in 0.4.0

- New: trades from Orca and Meteora, `WalletHistory`, `solana.profit`, `CoinFeed`, and the package `solana.yellowstone`.
- `Venue` has six new cases. A `match` that lists every case needs an arm for each.
- `Receipt.trades` gives more trades than before, and a Jupiter route with one hop through Orca or Meteora now names its pool.
- Fixed: a token account that pays itself, such as a referral fee to the trader's own account, no longer counts as having paid.
- Fixed: the text of an error no longer has the server's address, which can hold a key.
- A `HealingStream` can compare what came with the server's list, with `check_every_ms`, and leaves out transactions that somebody only tried out on the server.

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
