# Solana for Blood

A library for [Blood](https://blood-lang.org) programs that read Solana and prepare transactions for a wallet to sign: trades from 13 exchanges in one form, who sent what to whom, a wallet's holdings, history and profit, live streams, and legacy, v0 and v1 transactions.

> **Experimental and unaudited.** Blood is early pre-alpha, its ownership checker has known gaps, and its TLS is unaudited. Don't let money depend on this library alone. It never holds a private key, signs or sends a transaction. See [SECURITY.md](SECURITY.md).

| Package | Contents | Network |
|---|---|---|
| `solana` ([`core/`](core/)) | Addresses, base58, token accounts, mints and Token-2022, trades, profit, and reading and building transactions | None: `caps: []` |
| `solana.rpc` ([`rpc/`](rpc/)) | Balances, wallets and their history, trades, whole blocks, trying transactions before signing, live streams that mend themselves, new pump.fun coins | HTTPS and WebSocket |
| `solana.yellowstone` ([`yellowstone/`](yellowstone/)) | Whole transactions, accounts and slots as they happen, from a provider's Yellowstone gRPC server | gRPC over TLS |

[Install](#install) · [First program](#first-program) · [Common jobs](#common-jobs) · [Limits](#limits) · [Speed](#speed) · [How it was checked](docs/checks.md) · [Changes](CHANGELOG.md)

## Install

It needs **Blood 0.0.28** or 0.0.27, and does not build with 0.0.26. Newer ones may need changes here first: Blood breaks things between versions.

**The quick way is the starter**, a small project with everything in place. It prints what a wallet holds and its last trades:

```sh
git clone https://github.com/emberet/blood-solana
cp -R blood-solana/starter my-app && cd my-app
blood pkg lock
blood run -- WALLET
```

`WALLET` is any Solana address. The first `blood pkg lock` fetches Blood's own packages from GitHub, which takes about 20 seconds and prints nothing until it is done. The program is [`starter/main.blood`](starter/main.blood).

**To add it to a project you have** that needs no network access, only `solana`:

```sh
blood pkg add github:emberet/blood-solana@v0.6.1 --path core --name solana
```

The `--name` is needed, because Blood does not take a name from the address. For the network, `blood pkg add` wants the access of Blood's own `http` package written down first. So put these lines inside `Package { }` in `package.blood` by hand, in place of a `deps` that is there already, and then run `blood pkg lock`:

```blood
deps: [
    Dep { name: "solana", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.6.1", path: "core" }, caps: [] }
    Dep { name: "solana.rpc", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.6.1", path: "rpc" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
]
grants: [
    Grant { source: .Blood, via: ["http", "schedule"], caps: [.Clock] }
    Grant { source: .Blood, via: ["http", "tls"], caps: [.Fs] }
    Grant { source: .Blood, via: ["http", "tls.io"], caps: [.Fs, .Net] }
]
```

Yellowstone needs [two more lines](#yellowstone-grpc).

## First program

This is a whole program that prints how much SOL a wallet has. Put it in `main.blood` in your copy of the starter. In a package with another name, that name goes after `namespace`:

```blood
namespace starter

pub fn main() -> u8 needs { std.sys.Env, std.sys.Stdio } {
    let args = std.os.args()
    let wallet = solana.Pubkey.parse(if args.len() > 0 { args[0] } else { "" }) catch {
        _ => {
            std.sys.Stdio.eprintln("give it one Solana address")
            return 2
        }
    }
    // Solana's public server, or your provider's
    let server = solana.rpc.Endpoint.new(std.sys.Env.var("SOLANA_RPC_URL") ?? solana.rpc.MAINNET)
    match provide { solana.rpc.Host } { try server.balance(wallet) } {
        .Ok(lamports) => {
            std.sys.Stdio.eprintln("$lamports lamports, and 1,000,000,000 of them are 1 SOL")
            0
        }
        .Err(e) => {
            std.sys.Stdio.eprintln("$e")
            1
        }
    }
}
```

**Every amount is a whole number of the smallest unit**, unless it says otherwise: lamports for SOL, and for a token its own unit, with `decimals` beside it.

### Examples

Each one is a small whole program. Run them from a clone of this repository, such as `blood run examples.trades.main -- SIGNATURE`. All that use the network take a server's address from `SOLANA_RPC_URL`, except `yellowstone`, which takes it as an argument.

| | |
|---|---|
| **Read** | [`first`](examples/first.blood), [`token`](examples/token.blood), [`wallet`](examples/wallet.blood), [`known`](examples/known.blood), [`trades`](examples/trades.blood), [`transfers`](examples/transfers.blood), [`block`](examples/block.blood), [`inspect`](examples/inspect.blood) |
| **History** | [`history`](examples/history.blood) first, and then [`profit`](examples/profit.blood) on the progress file that it saved, not on the CSV |
| **Live** | [`watch`](examples/watch.blood), [`follow`](examples/follow.blood), [`coins`](examples/coins.blood), [`yellowstone`](examples/yellowstone.blood) |
| **Prepare** | [`simulate`](examples/simulate.blood) |

These two need nothing but a network:

```sh
blood run examples.token.main -- EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
blood run examples.watch.main -- 20 10
```

They look up USDC on mainnet, and print up to 20 pump.fun trades as they happen, for at most 10 seconds.

A coding agent that works in your project sees only the packages. `blood show solana.Trade --docs` prints a type with its notes and traps.

## Common jobs

### Read trades

One record for every venue: pump.fun, PumpSwap, Raydium (AMM v4, CPMM, CLMM and LaunchLab), Orca Whirlpools, Meteora (DLMM, DLMM Pro, DAMM v1, DAMM v2 and its launch curve DBC) and Jupiter. It has the pool, the trader, both tokens with exact amounts, the fees, the slot and the signature.

```blood
fn show_trades(server: solana.rpc.Endpoint, signature: solana.Signature) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for t in server.trades(signature)? ?? [] {
        std.sys.Stdio.write_out("${t.venue}: ${t.trader} paid ${t.amount_in} of ${t.token_in} for ${t.amount_out} of ${t.token_out}\n")?
    }
}
```

- **A route counts once**, from its first token to its last, for Jupiter, PumpSwap's `multi_hop_swap`, Orca's `two_hop_swap` and Raydium CLMM's `swap_router_base_in`. Other apps' routes are listed as the separate trades they make.
- **Amounts are what the trader paid and got**, all fees included. They come from the token transfers that ran, not from what a venue says.
- **A trade that cannot be read for sure is left out.** So an empty list can also mean a kind of trade this library does not know.
- **Fees are what the venue states, and what a token kept for itself.** Some Token-2022 tokens keep a part of every transfer. That part is listed as `.Token`, for the trader's two tokens, if the balances can tell how much it was.
- An empty fee list does not mean free: AMM v4 does not state its pool fee, and neither do older CLMM trades.
- **The bought token can go to another wallet.** `trader` is who paid. What each wallet gained is in `Receipt.activity`.
- **Trades from before about October 2023** are put together with the help of the logs, because servers do not say which instruction ran which. Where Solana cut the logs that is not possible, and neither is it with a server that keeps no logs: `Receipt.can_read_trades` is false then, and a wallet history lists the transaction as unread.

To read a saved reply without a network, use `solana.rpc.read_receipt` and `solana.Receipt.trades`. For anything that is not a trade, `Receipt.instructions` gives every instruction that ran, inner ones included, with its program, accounts, data and depth.

#### All trades in a block

```blood
fn show_block(server: solana.rpc.Endpoint, slot: u64) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    match server.block(slot)? {
        .Found { block } => {
            for r in block.receipts { for t in r.trades() { std.sys.Stdio.write_out("${t.venue}: ${t.amount_in} of ${t.token_in}\n")? } }
            std.sys.Stdio.write_out("${block.unread.len()} transactions could not be read\n")?
        }
        // skipped, not settled yet, deleted and so on: each one says so
        other => std.sys.Stdio.write_out("$other\n")?
    }
}
```

It is one request with a reply of 4 to 8 MiB, and some providers count it as several. A slot without a block is an answer and not an error.

### See who sent what to whom

`Receipt.transfers` gives every transfer of SOL and tokens in a transaction, in the order they ran, with the wallets on both sides and not only their token accounts. New and burned tokens are in it too.

```blood
fn show_transfers(server: solana.rpc.Endpoint, signature: solana.Signature) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    let .Some(receipt) = server.receipt(signature)? else { return }
    let .Some(transfers) = receipt.transfers() else { return }
    for t in transfers {
        // new and burned tokens have one side only, and are left out here
        if t.from is .Some(from) && t.to is .Some(to) && t.mint is .Some(mint) && t.arrived is .Some(units) {
            std.sys.Stdio.write_out("$from sent $to $units of $mint\n")?
        }
    }
}
```

[`examples/transfers.blood`](examples/transfers.blood) prints the last ones of a wallet, with the time, the amount as text and the token's name:

```sh
blood run examples.transfers.main -- WALLET
```

- **`.None` is not the same as an empty list.** It means that the transfers cannot be told, for example in old transactions whose logs were cut.
- **`amount` left and `arrived` came.** They differ if the token keeps a fee from transfers. Either is `.None` if the balances cannot tell it.
- **What a closed account had is what the instructions had left there.** If a program put SOL of its own into the account just before, `amount` is too low by that. For wrapped SOL it is checked against the balance of the receiver, and `.None` if it does not fit.
- **It is not all that moved.** A program can take SOL from its own accounts without a transfer, as pump.fun does when it pays a seller. Network fees, rewards and confidential transfers are not in it. What a wallet gained or lost in total is in `Receipt.activity`.
- **An account can be given to another owner**, with all that is in it. That is no transfer and is not listed. `to` is the owner at the time of the transfer.
- **`trade` tells which trade a transfer was part of.** `.None` does not prove that it was in none, because it can be a trade that this library does not read.
- **A payment is only final once the chain says so**, which `Endpoint` asks for by default. Compare the mint, not the name.

### Show amounts and names

`solana.units_text` writes an amount for people, exactly, and `solana.parse_units` reads what a person wrote. It never rounds: it refuses signs, spaces, `1,000`, `1e6` and more digits than the token has. `units_text_full` keeps the zeros at the end, so that a table lines up.

```blood
fn read_amount(typed: str) -> Option<str> {
    // USDC has 6 decimals: `1.50` is 1,500,000 units
    let .Some(units) = solana.parse_units(typed, 6) else { return .None }
    .Some("$units units, or ${solana.units_text(units, 6)} USDC")
}
```

`Endpoint.token_names` gives what tokens call themselves, from the mint itself for Token-2022 and from Metaplex for the others:

```blood
fn show_names(server: solana.rpc.Endpoint, mints: [solana.Pubkey]) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for found in server.token_names(mints)? {
        if found is .Some(t) { std.sys.Stdio.write_out("${t.mint} calls itself ${t.name}\n")? }
    }
}
```

**Anyone can give a token any name**, also that of a famous one, so tell tokens apart by the mint. The text is a stranger's: before you print it or put it on a page, take out what your terminal or browser would obey. It takes two requests for each 100 different tokens. A token without a name in those two places is `.None`.

### List a wallet

```blood
fn show_wallet(server: solana.rpc.Endpoint, wallet: solana.Pubkey) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for h in server.holdings(wallet)? {
        std.sys.Stdio.write_out("${h.amount} of ${h.mint}, with ${h.decimals} decimals\n")?
    }
}
```

It covers both token programs. SOL itself is `Endpoint.balance`. A wallet with more than about 20,000 token accounts is too much for one reply, and gives an error.

**Not every server can do this.** It needs `getTokenAccountsByOwner`, which Solana's own server software [drops in version 5.0](#limits). On a server without it, the error names the method, and `Error.is_missing_method` is true. Then use a provider that still has it, or ask for tokens you know, which works everywhere:

```blood
fn show_known(server: solana.rpc.Endpoint, wallet: solana.Pubkey) needs { http.Client, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    for h in server.holdings_of(wallet, [solana.ids.USDC, solana.ids.USDT])? {
        std.sys.Stdio.write_out("${h.amount} of ${h.mint}\n")?
    }
}
```

`holdings_of` looks only at the wallet's standard account for each token. It misses what is in any other token account, so it never shows that a wallet holds nothing else.

#### Amounts as wallets show them

Some tokens, such as those of shares, ask apps to multiply amounts by a factor, for example after a split. `Endpoint.shown_holdings` and `shown_holdings_of` give the amount that wallets show, the factor, and since when it counts, without an extra request. `amount` stays the exact number of units. A token that adds interest has a reason there and no amount.

### Read a wallet's history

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

**Before you trust the result, check three things:** `progress().is_complete`, that `unread` is empty, and that `starts_with_sol` is `.None`. The last one tells when the wallet had SOL before its oldest transaction found, so the server may have thrown older ones away.

It can stop and go on: `save` gives text that `load` reads, and `refresh` looks for what is new and tries again what could not be read. [`examples/history.blood`](examples/history.blood) does that, and writes a CSV file with the time, venue, tokens, amounts, fees and signature:

```sh
blood run examples.history.main -- WALLET trades.csv progress.txt
```

- **It takes time.** Each transaction is one request, and Solana's free server answers about one a second. It waits as long as the server asks when there are too many. A used-up quota or a refused key stops it at once, and it stays unfinished. A provider's server is faster: put its address in `SOLANA_RPC_URL`.
- **It is quicker with many providers:** see [below](#quick-history).
- **It needs `getTokenAccountsByOwner`**, as [above](#list-a-wallet). On a server without it, it fails at once and never counts as complete.
- **`unread` tells what is missing:** transactions that the server does not have, stretches where a token account changed in between, and exchanges by means that this library does not read.
- **Trades that an app makes from its own account** count as the wallet's if one instruction shows what the wallet gave and got. Otherwise they are in `unread`.
- **Before 14 December 2021** Solana's server does not say whose a token account was. Trades from then are listed, and `unread` names them, because what else moved is not known. Tokens that came or left without a trade are not seen at all. A wallet with more than about 30,000 token accounts gives an error.

#### Quick history

With `HistoryOptions { quick: true }`, or `--quick` for the example and the report, it first gets many whole transactions at a time with `getTransactionsForAddress`. Then it lists everything as it does without this and reads what is missing, so the result is the same. This is what the providers' own pages say, read on 30 December 2026:

| Server | Whole transactions at a time | Finds those of token accounts | Tried with this library |
|---|---|---|---|
| [Helius](https://www.helius.dev/docs/rpc/gettransactionsforaddress) | 1,000, for 10 credits for each 100 | Yes, from December 2022 on | Yes, with 0.5.0 |
| [QuickNode](https://www.quicknode.com/docs/solana/getTransactionsForAddress) | 1,000 | Yes | No |
| [Triton](https://docs.triton.one/chains/solana/gettransactionsforaddress) | 100. It gives 100 if asked for more | Yes | No |
| [Alchemy](https://www.alchemy.com/docs/chains/solana/solana-api-endpoints/get-transactions-for-address) | 100 | It does not say | No |
| [Shyft](https://docs.shyft.to/solana/get-transactions-for-address) | 100. It refuses to be asked for more. It has only the last two epochs, which is about two days | Yes | No |
| Solana's own server | It does not have the method, and gives an error | | |

- **You do not have to say which it is.** It starts with 100 at a time, asks for more only while the server gives more, and goes back to 100 if that is refused. What a server leaves out is read one by one.
- A wallet with many token accounts gains less, because each still takes a request, and one more if it has anything new. One with 394 transactions and about 300 accounts took two minutes with 0.5.0, which did not make that second request yet. It takes longer now, and was not measured again.

#### What failed transactions cost

A failed transaction changes nothing and still costs its fee. `failed_fees` adds up what the wallet paid for those. A quick history knows most of them at once. Otherwise `read_failed_fees` asks for them, one request each:

```blood
fn show_failed(mut h: solana.rpc.WalletHistory, server: solana.rpc.Endpoint) needs { http.Client, std.sys.Clock, std.sys.Stdio } fails { solana.rpc.Error, std.sys.IoError } {
    h.read_failed_fees(server, solana.rpc.HistoryOptions {})?
    let f = h.failed_fees()
    std.sys.Stdio.write_out("${f.failed} failed, and ${f.known} of them cost ${solana.units_text(f.lamports, 9)} SOL\n")?
}
```

If `known` is less than `failed`, the sum can be too low. It is in no profit and not in the report. A history that was saved after this does not open in 0.5.1.

### Work out profit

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
- **Money beside trades is not in the profit.** Apps often take a part, and tips and deposits leave too. `solana.money_beside_trades` lists all SOL, USDC and USDT that moved outside trades, with totals. The chain does not say what a payment was for, so they are not called fees and not taken off. **A wallet can have a profit here and hold less than before**, so show both.
- The network's fees are a total of their own, without those of [failed transactions](#what-failed-transactions-cost). This is arithmetic, not tax advice.

### Prepare a transaction

```blood
fn send_sol(from: solana.Pubkey, to: solana.Pubkey, blockhash: solana.Pubkey) -> str fails { solana.BuildError } {
    let message = solana.Message.build(from, [solana.instructions.transfer(from, to, 1_000_000)], blockhash)?
    solana.Transaction.unsigned(move message)?.to_base64()
}
```

The result has a blank signature, in the base64 form that wallets take. **A blockhash is good for about 30 seconds**, so get it last, with `Endpoint.latest_blockhash`.

**For new code, use v1** ([SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)). It was 60% of the 7,324 transactions in 13 mainnet blocks of 30 December 2026. It needs no lookup tables and has room for 4,096 bytes. Its limits and its whole priority fee, in lamports, are part of the message. This measures them first:

```blood
fn v1_message(server: solana.rpc.Endpoint, payer: solana.Pubkey, work: [solana.Instruction]) -> Option<solana.Message> needs { http.Client } fails { solana.rpc.Error, solana.BuildError } {
    // the widest limits, only to measure with
    let widest = solana.Config { compute_unit_limit: .Some(solana.rpc.MAX_COMPUTE_UNITS), loaded_accounts_bytes: .Some(solana.rpc.MAX_LOADED_ACCOUNTS_BYTES) }
    let draft = solana.Message.build_v1(payer, work, solana.ids.SYSTEM, widest)?
    let writes = draft.writable_keys([]) ?? []
    // a tenth more than it used. It is `.None` if the transaction would fail.
    let .Some(limits) = server.measure(solana.Transaction.unsigned(draft)?)?.v1_limits(10) else { return .None }
    let price = server.priority_fees(writes)?.middle
    let config = solana.Config {
        priority_fee: solana.rpc.priority_fee_total(price, limits.compute_units)
        compute_unit_limit: .Some(limits.compute_units)
        loaded_accounts_bytes: .Some(limits.loaded_accounts_bytes)
    }
    .Some(solana.Message.build_v1(payer, work, server.latest_blockhash()?.hash, config)?)
}
```

A transaction that goes over a limit fails and still costs the fee, so give more room where prices move. Solana's servers know only the lowest fee that got into each block, which is often 0. So the fee is a place to start, not a promise.

**For legacy and v0**, `Endpoint.simulate` gives a compute limit and `priority_fees` a price for `solana.instructions.compute_unit_limit` and `compute_unit_price`:

```blood
fn what_to_pay(server: solana.rpc.Endpoint, message: solana.Message) -> Option<(u32, u64)> needs { http.Client } fails { solana.rpc.Error, solana.BuildError } {
    let writes = message.writable_keys([]) ?? []
    let result = server.simulate(solana.Transaction.unsigned(message.clone())?)?
    if result.suggested_limit() is .Some(limit) { .Some((limit, server.priority_fees(writes)?.middle)) } else { .None }
}
```

Neither call signs or sends anything. To fit more accounts into v0, read a lookup table with `solana.LookupTable.parse` and build with `solana.Message.build_with_tables`. Solana has [a proposal to remove v0](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0741-remove-transaction-v0.md).

A v1 message may have 64 accounts. [SIMD-0596](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0596-increase-txv1-account-lock-limit-to-96.md) raises that to 96, but was not on yet on mainnet on 29 December 2026. When it is, give `solana.V1_ACCOUNTS_SIMD_0596` to `Message.build_v1_up_to`.

### Follow the chain live

[`examples/watch.blood`](examples/watch.blood) is a whole program. `Stream.open` connects, `subscribe_account`, `subscribe_logs`, `subscribe_signature` and `subscribe_slots` choose what to follow, and `next` gives one event at a time.

- **Events can be missed, and can come twice.** Solana's public server left out all of 4 in 187 slots and sent about 80 of them two or three times, in a test on 30 December 2026. It also ended busy streams after about a minute. Go by the signature before you add anything up. A `Stream` never reconnects on its own, so read the state again after opening another, or use a `HealingStream`.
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

### New coins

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

### Yellowstone gRPC

`solana.yellowstone` is a package of its own, because it needs Blood's `grpc`. It takes a provider's address and token: `solana.yellowstone.GrpcServer { url: "https://HOST", token: "..." }`.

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

- **A drop loses no transaction** as long as the server still has it: the stream starts again from a little before where it was, and tells nothing twice. If the server no longer has everything, there is a `Gap` with the slots. **An account can lose changes:** if it changed several times in one slot during the drop, only the last one may come, without a `Gap`.
- **Tokens sent to a wallet** often do not name the wallet. `GrpcStream.open_with_token_accounts` finds those too. Servers from before June 2026 ignore it without a word.
- **It needs a provider** for mainnet, and most charge for it. Helius has a free one for devnet.
- To add it to a project, put these two beside the [other lines](#install), one in `deps` and one in `grants`:

```blood
Dep { name: "solana.yellowstone", source: .Git { url: "https://github.com/emberet/blood-solana.git", tag: "v0.6.1", path: "yellowstone" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
Grant { source: .Blood, via: ["solana.yellowstone", "grpc"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
```

### Token-2022

`solana.Mint.extensions` reads a mint's transfer fee, transfer hook, permanent delegate, frozen by default, non-transferable and metadata, and `solana.TokenAccount.extensions` the fees kept in an account. `solana.Mint.rules` reads who can close the mint, who can pause all transfers, and the factor for shown amounts. Extensions that nothing here reads are listed by number in `unknown`, together with those three. This gives what arrives of a transfer:

```blood
fn arrives(server: solana.rpc.Endpoint, mint: solana.Pubkey, amount: u64) -> Option<u64> needs { http.Client } fails { solana.rpc.Error } {
    let account = server.account(mint)?
    if account is .Some(a) && a.owner == solana.ids.TOKEN_2022 && solana.Mint.extensions(a.data) is .Some(x) {
        return if x.transfer_fee is .Some(fee) { .Some(fee.received(amount, server.epoch()?)) } else { .Some(amount) }
    }
    .None
}
```

### Read from the network

Calls need `http.Client`, which is also what `solana.rpc.Asks` stands for. Provide `solana.rpc.Host` in `main`, and `http.Client.Stub` in tests: [`rpc/rpc_tests.blood`](rpc/rpc_tests.blood) shows how.

`solana.rpc.Host` prefers IPv4, and streams need it. Blood 0.0.28 refuses to connect on networks that reach IPv4 servers through `64:ff9b::` addresses, because it takes them for private ones.

**Answers are final by default.** `Endpoint` asks for `.Finalized`, which cannot be undone. On mainnet that came 0.04 seconds after `.Confirmed` (the middle of 211 slots on 29 December 2026). For `.Confirmed`, write `Endpoint { commitment: .Confirmed, ..Endpoint.new(url) }`.

### Coin check

[`coin/`](coin/) is a page where anyone can paste a coin and see who can print more, freeze, take, tax or pause it, and who made it if it came from pump.fun, or a wallet and see the coins it holds. It also shows the largest holders and what connects them, live changes, and where a wallet's SOL came from. The same program is on the home page of [bloodsolana.com](https://bloodsolana.com), which has a design of its own. The core reads the reply in the visitor's browser, so the page needs no server of its own. [Its README](coin/README.md) has its limits.

### Make a wallet report

[`report/`](report/) is a program that writes a wallet's trades and profit as files for a spreadsheet:

```sh
blood run report.main -- WALLET FOLDER
```

- **`trades.csv`** has a line for each trade, with the time in UTC, both tokens and amounts, the exchange, the fees and the signature. **`profit.csv`** has a line for each token. **`not_included.csv`** has everything that could not be read or is in no profit, with the reason, and the money that moved beside trades. If something could not be read, its first line says so.
- **Amounts are the exact ones.** For tokens with a factor, the columns with `shown_now` have what wallets show today.
- **It can be stopped.** What it has read is in `progress.txt` in the same folder. Run it again with the same folder and it goes on. After it has finished, that adds what is new. No report is written for a history that is not complete.
- **It runs on your computer** and sends the wallet's address to one server: Solana's own, or the one in `SOLANA_RPC_URL`. It never asks for a private key or recovery words.
- A spreadsheet can round long numbers when it shows them. Fees of failed transactions are not counted. **This is arithmetic, not tax advice.**

[`report/sample/`](report/sample/) has the files for a made-up wallet. `--average` uses the average cost and not first in, first out, and `--quick` is for [providers that can](#quick-history).

## Limits

- **Signing and sending** are left out on purpose.
- **Address derivation is slow**: see [Speed](#speed).
- **Trades on other venues** are not read, except inside a Jupiter route. An empty list can mean a kind of trade that this library does not know.
- **Some trades on known venues are left out, and nothing says so:** through Raydium CLMM's router before about the middle of 2023, when it listed its accounts in another way; some where a token that keeps a fee came in several parts to an account that was closed again; and Jupiter round trips that name an account that got nothing.
- **A history is only as whole as the server's.** Many servers keep no old transactions.
- **Servers that offer only TLS 1.2 are refused.** Blood's TLS speaks 1.3 and nothing older. The error says that the server does not have TLS 1.3.
- **Solana's own server software, Agave, is about to change.** Version 5.0 [removes six methods that search accounts](https://github.com/anza-xyz/agave/blob/master/CHANGELOG.md). One of them is `getTokenAccountsByOwner`, which `holdings`, `shown_holdings`, wallet histories and the report need. On 30 December 2026 it had no fixed date, and the Solana Foundation expected it in January 2027.
- **Most other methods that read may move too.** By [the Solana Foundation's plan](https://solana.com/upgrades/rpc-v2-0-and-agave-rpc-removal), servers of another kind answer them, behind the same address of your provider. Those refuse `.Processed` unless the provider turns it on, so keep `.Finalized` or use `.Confirmed`. What Solana's free server will answer then was not announced. For `getTokenAccountsByOwner` it already used such a server that day.
- **What tokens looked like in the past** is not known: a mint keeps only its last two factors for shown amounts.
- **Fees of failed transactions** are in no profit or report. [`failed_fees`](#what-failed-transactions-cost) has them.
- **Token-2022's confidential transfers and interest** are not read.
- **Yellowstone's blocks, entries and filters by cuckoo hash** are not there. It was never run against a provider's mainnet server.
- **Another project also calls its package `solana`.** One program cannot use both.
- Transactions of a version after v1 are named as such and not read.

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

These were measured for 0.5.0 with Blood 0.0.26. 0.6.0 with Blood 0.0.27 was compared with 0.5.1 in turns on 30 December 2026: every operation in the table was within 3% or faster. Blood 0.0.28 makes the same machine code of the benchmark as 0.0.27. **Reading saved transactions with all their results took 39 to 55% less time**, because long base58 is read faster, and reading the trades from them took up to 4% more. **Reading base58 depends on the program around it:** the same instructions took between 7 and 35 nanoseconds for an address in different builds. With Blood 0.0.23 it was between 8 and 15. An address to an owned string is about 20% slower than with 0.0.23, because of a change in Blood. If you derive many addresses, use Rust for that part. JavaScript's `@solana/kit`, `@solana/web3.js` and `bs58` were slower in every operation they were measured in, for 0.2.0. Go libraries were not measured. [`bench/`](bench/) has the programs and the rules.

## How it was checked

Against Solana's own Rust code, Token-2022's Rust code, the balances that the chain recorded, and Helius: [docs/checks.md](docs/checks.md) has each check, its numbers and what was not checked. The scripts are in [`tools/`](tools/).

## License

[MIT](LICENSE). An independent project, not made or endorsed by Anomaly or the Solana Foundation.
