# Changes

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
