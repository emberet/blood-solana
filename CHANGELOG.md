# Changes

## Not released yet

- **The coin check**, a page in [`coin/`](coin/): paste a coin and see who can print more, freeze, take, tax or pause it, and who made it on pump.fun. Paste a wallet and see its SOL, where that came from, and its coins. A coin's largest holders, what connects them and live changes are there too. The library itself has no changes.

## 0.6.1

This version is built and tested with **Blood 0.0.28**. Nothing in the library's code changed, so it reads and answers as 0.6.0 does.

- Nothing to change in your code. To use Blood 0.0.28, raise `toolchain` in your `package.blood` and run `blood pkg update`.
- Blood 0.0.27 still builds it, and 0.6.0 works with Blood 0.0.28 too.
- The starter names Blood 0.0.28.

## 0.6.0

This version tells where money went, and closes more ways to lose a part of a history without a warning. **It needs Blood 0.0.27.**

**New**

- `Receipt.transfers`: who sent what to whom, SOL and tokens, with the wallets on both sides and what a token kept for itself. The example is [`examples/transfers`](examples/transfers.blood).
- `Endpoint.token_names`, `TokenName` and `metaplex_address`: what tokens call themselves, from the mint or from Metaplex.
- `units_text`, `units_text_full` and `parse_units`: exact amounts for people, both ways.
- `WalletHistory.failed_fees` and `read_failed_fees`: what failed transactions cost the wallet.
- Trades through Raydium CLMM's own router, `swap_router_base_in`. A route counts once.
- [Quick history](README.md#quick-history) works with servers that give 100 transactions at a time and refuse to be asked for more. A server that refuses it for a wallet's token accounts is read the other way.
- Errors of `solana` have a text: `"$e"` says what is wrong.
- `solana.rpc.Asks` is a short name for what a function needs to ask a server.
- Servers may send replies compressed. Solana's public server did, on 30 December 2026: a block of 4.1 MB came as 1.3 MB.
- `tools/transfer_check.py` compares transfers with the balances that the chain recorded.

**Fixed**

- **A history could lack transactions without a warning** on a server that lists fewer than 1,000 at a time. A list ends only when nothing more comes now.
- **`Endpoint.transaction` and `accounts` took an answer to another question.** They check now that it is the transaction that was asked for, and that there is an answer for each address.
- **Jupiter routes that pay out plain SOL straight to a wallet were missing** from the trades, without a warning.
- `Simulation.suggested_limit` was 300 if the server did not say how much was used. A transaction with that limit fails and costs its fee. It is `.None` now.
- A made-up transaction from a hostile server could keep a program busy for a minute, or stop it. Yellowstone refuses parts that are too long for a transaction and transactions without a signature, and long instruction data is read faster.
- Errors say in words when a server lacks TLS 1.3 or has a certificate that nobody trusted has signed.
- `examples/watch` printed a trade again when the server sent it again.

**What may surprise you**

- **Blood 0.0.26 does not build it.** Each `Grant` in your `package.blood` needs a `source`: put `source: .Blood,` in front of `via`, also in the one for Yellowstone. Blood 0.0.26 refuses that line, so change both together. The [README](README.md#install) has the lines to copy.
- **TLS is a service of its own in Blood 0.0.27.** `solana.rpc.Host` provides it, and `Sockets`, `Healers` and `Callers` ask for it, so nothing changes if you use those. If you list the parts yourself, or call `GrpcStream.close` in a function that does, add `tls.Tls` to what it needs, `tls.Unaudited` to what you provide, and `Dep { name: "tls", source: .Blood, caps: [.Fs] }` to your package. Then take out the grant for `["http", "tls"]`, because Blood refuses to have both.
- **Provide `Host` once, around everything.** A stream that is opened inside one `provide` and read inside another worked with 0.5.1. Now it compiles and fails when it runs, because Blood ties a safe connection to its `provide`.
- **Some calls fail where they gave a wrong answer before**, with `Error.BadReply`: see the second fix above.
- `Receipt.trades` gives more trades: those of CLMM's router, and Jupiter's that pay out plain SOL. **Read an old wallet again from the start** to have them in its history, and also if your server lists fewer than 1,000 transactions at a time: `refresh` only looks for newer ones.
- Reading a history takes one more request for each token account that has news, so it takes longer.
- A history on which `read_failed_fees` was called does not open in 0.5.1. All others do, and those of 0.4.0 and later open here.
- No public type, function or field of 0.5.1 was removed or changed, apart from what the bundles above ask for.

## 0.5.1

This version fixes answers that were wrong or missing without a warning.

**Fixed**

- **Trades from before about October 2023 were missing without a warning.** They are read now, and one that cannot be is listed as unread. A history that an older version saved keeps them as read without trades, so read an old wallet again from the start.
- **An unfinished history could look finished.** Too many requests never marks a transaction as unread any more, the wait that a server asks for is kept, and a used-up quota or a refused key stops the history at once and leaves it unfinished.
- A trade from before 14 December 2021 no longer looks as if its tokens had vanished. `unread` names it, because servers did not say then whose the token accounts were.
- After a split, `examples/wallet` showed a tenth of what wallets show.
- Yellowstone: a stream that gets pings but no new slots connects again, and a short fault of the server no longer skips what was missed.
- One wrong slot number from a server could silence a Yellowstone stream or a `HealingStream` for good. A slot counts only once a later one confirms it now.
- A transaction of a later version is called unsupported and not cut short.
- A blockhash is good for about 30 seconds. The notes said a minute.

**New**

- `solana.money_beside_trades`: SOL, USDC and USDT that moved outside trades, such as what an app takes. It is shown beside the profit in the wallet report and the profit example.
- `Endpoint.shown_holdings`, `shown_holdings_of`, `shown_amounts` and `chain_time`, `Mint.rules` and `MintRules.show`: amounts as wallets show them.
- `Endpoint.block` and `read_block`: a whole block, with an answer of its own for each way of having none.
- `Receipt.instructions`: every instruction that ran. `Receipt.can_read_trades` tells an empty list from one that cannot be read.
- `Endpoint.measure`, `Measured.v1_limits` and `priority_fee_total`: the limits and the fee that a v1 transaction states.
- `WalletHistory.starts_with_sol` (which the report and the profit example tell too) and `WalletActivity.knows_accounts`: signs that something older is missing or not known.
- `GrpcStream.open_with_token_accounts`: also finds tokens sent to a wallet that the transaction does not name.
- The pool fee of Raydium CLMM trades, which it states now.
- A [starter](starter/) to copy, a `block` example, and `SOLANA_RPC_URL` in every example that uses the network.
- `tools/fresh_blocks.py` looks through new blocks for what this library does not know.

**What may surprise you**

- Everything written for 0.5.0 compiles. No public type or function changed.
- The profit example starts with a line about the history and has two new kinds of line. The report's CSV files have new columns at the end, and `not_included.csv` has more lines, with sums of lines above them.
- CLMM trades have a pool fee now. It was always part of the amounts, which are the same.
- A history can wait longer than `longest_wait_ms` if the server asks for it, up to 10 minutes. A server that refuses only `getBlock` with 401, 402 or 403 stops it.
- `examples/wallet` and `examples/known` leave out needless zeros.

## 0.5.0

- New: the [wallet report](README.md#make-a-wallet-report), `Endpoint.holdings_of`, `HistoryOptions.quick`, `Error.is_missing_method` and `Message.build_v1_up_to`.
- **`Endpoint` and Yellowstone's `Filters` now ask for `.Finalized` by default**, and not `.Confirmed`. Calls that cannot use `.Processed` ask for `.Finalized` too. To keep the old way, set `commitment: .Confirmed`.
- `HistoryOptions` has a new field, `quick`. Code that names every field needs it.
- A server that does not have a method gives an error that names it, with the code -32601. That includes one that Solana's public server has shut off, which it says with HTTP 429. A wallet history then stops at once and does not try again.
- Needs Blood 0.0.26.
- Histories saved by 0.4.0 still open. One that was read with `quick` does not open in 0.4.0.

## 0.4.0

- New: trades from Orca and Meteora, `WalletHistory`, `solana.profit`, `CoinFeed`, and the package `solana.yellowstone`.
- `Venue` has six new cases. A `match` that lists every case needs an arm for each.
- `Receipt.trades` gives more trades than before, and a Jupiter route with one hop through Orca or Meteora now names its pool.
- Fixed: a token account that pays itself, such as a referral fee to the trader's own account, no longer counts as having paid.
- Fixed: the text of an error no longer has the server's address, which can hold a key.
- A `HealingStream` can compare what came with the server's list, with `check_every_ms`, and leaves out transactions that somebody only tried out on the server.

## 0.3.1

- A trade's fees now have what a token kept for itself on every venue. Before, only CPMM and CLMM trades had it. No amount changed.
- The trades were compared with an outside service.

## 0.3.0

- New: trades from PumpSwap, Raydium and Jupiter, `Endpoint.holdings`, Token-2022 extensions and fees, `Endpoint.simulate` and `Endpoint.priority_fees`, and `HealingStream`.
- Everything from 0.2.0 works as it did.

## 0.2.0

- New: live streams, building with lookup tables, and `TransactionView` for reading without copying.
- `BuildError` has a new case, `TableTooLong`. A `match` that lists every case needs an arm for it.
