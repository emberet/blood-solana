# How it was checked

The newest version comes first. Older checks still hold for what did not change since.

## For 0.6.1, on 31 December 2026

This version only moves to Blood 0.0.28, so the checks were run again to see that nothing changed. On macOS, and on Solana's public server only.

- **Reading transactions:** 1,395 from two new mainnet blocks read the same as with Solana's own code, and so did 20,000 damaged ones wherever both accept them.
- **Trades and transfers:** the 699 trades in the 347 saved mainnet transactions, all 13 venues included, and 1,489 balances that changed. Nothing is wrong.
- **Profit and the wallet report:** the same as in a second program for 1,000 and 300 made-up histories.
- **Yellowstone,** a pretend server only: `tools/yellowstone_check.py` finds nothing wrong with the 342 saved transactions that it had for 0.5.1. **With the 5 that 0.6.0 added it does,** and just the same with Blood 0.0.27 and with older code. The first drop comes earlier then, and the stream warns of 2 slots in which nothing was lost. In one case trades from before the stream had started are counted as lost. And in some runs a stream that was cut four times was still silent when its 38 seconds were over, with 49 of 285 trades and no error. That did not happen in 30 runs of that case alone, and its cause is not known.
  **Found after the release:** all of it was the check's fault. macOS can lose a reset that comes right after data, so the stream still had an open connection with nobody at the other end. It finds that out after 30 seconds without a slot, and the run was over before it was back. The check is mended, and has a connection that dies without a word as a case of its own. All 347 transactions pass, in 20 runs of 20.
- **TLS:** a balance, a whole block and five live trades from Solana's public server.
- **Not checked again:** anything with Helius, names, whole wallet histories, and trades in new blocks.

## For 0.6.0, on 30 December 2026

On Solana's public server only. No provider's server was used, paid or free. Blood 0.0.27, on macOS.

- **Reading transactions:** 915 from two new mainnet blocks read the same as with Solana's own code, and so did 20,000 damaged ones wherever both accept them (`tools/compare.py`).
- **Nothing changed by accident:** 68,000 damaged copies of saved transactions give the same trades, fees, activity and errors as with 0.5.1. So did 102,000 on an earlier build of the same day.
- **Trades:** 3,126 in 19,606 mainnet transactions, all 13 venues included. LaunchLab has only 10 of them. 0.5.1 gives the same, except for one Jupiter route that it left out. `tools/trade_check.py` cannot prove 6 transactions, where a token that keeps a fee came in several parts to an account that was closed again. This library leaves a trade out in each of those. Two Jupiter round trips that name an account that got nothing are left out as well.
- **Raydium CLMM's router:** four real swaps, all by one wallet, from USDT and through two pools. The balances prove each. No real one through a single pool or with a token that keeps a fee was found, so those were only tried with made-up transactions.
- **Transfers:** in 14,221 mainnet transactions, of which 5,433 had failed, what came and left by transfers is what each owner's balance changed by, for all but one of 12,022 balances that changed (`tools/transfer_check.py`). 13 transfers have something that is not known, and 3 old transactions could not be compared. In that one, a new position's token account was given to another owner after its token came, which is no transfer. A second decoder, written apart from this one, agrees on both wallets, the token and the amount for 1,136 sends of SOL, 1,813 of tokens and 357 closed accounts. 941 fees that were worked out from balances are what the tokens' own settings say. For SOL, everything that transfers do not explain was moved by programs from accounts of their own. **Never seen on mainnet,** and only tried with made-up ones or not at all: nonce withdrawals, transfers with a seed, burns that a mint has a say in, and an owner that changes before a transfer.
- **Names:** 1,238 mints read the same as with a separate program in Python (`tools/name_check.py`). For 826 of them Jupiter's list was asked too: 661 the same, 50 without a name in both, 14 that Jupiter names otherwise, 3 that only Jupiter names, and 98 that it does not list.
- **Wallet histories:** three wallets with 183, 111 and 362 transactions give the same files in 0.5.1 and 0.6.0, byte for byte. The first took 445 requests and not 316, because it has 129 token accounts. How much longer that takes was not measured. The replies were saved first, because the server refused `getTransaction` for long stretches.
- **Failed fees:** 204 failed transactions in two wallets, 202 of them paid by the wallet itself, for 2,209,094 lamports. Each is the fee that the chain recorded.
- **Quick history:** pretend servers with pages of 100, ones that refuse, and ones that lack things. **Not tried:** Helius with this version, Triton, QuickNode, Alchemy and Shyft.
- **Amounts:** 10,000 random amounts, with up to 255 decimals, are written as Python's `decimal` does, with and without the zeros at the end. For 10,000 random texts, 5,178 of them amounts and the others not, `parse_units` gives the same number or refuses as it should. The files in `report/sample` and those of 400 made-up histories are the same, byte for byte, as before the four copies of that code became one.
- **Compressed replies:** a block of 4,080,442 bytes came as 1,302,484 with gzip, and 11 transactions at 38% of their size. After unpacking they are the same.
- **Streams:** `examples/coins` told all 32 launches of a minute on mainnet. `examples/watch` told the same as the blocks in 4 of 6 slots, and the server sent the other 2 twice. A recorder without Blood saw the same from the server: of 187 slots it left out 4, sent about 80 two or three times, and ended streams on busy addresses after 45 to 84 seconds. The example leaves out what comes twice now: in 40 seconds it printed 2,484 trades.
- **TLS:** a certificate from an unknown authority and a server with TLS 1.2 only are refused for requests, streams and Yellowstone.
- **Yellowstone:** a pretend server only. **It was not run against any provider's server.**
- **Old code:** 0.5.1's own examples, report and benchmark compile and pass with only the Blood version and the grants changed, and its README code compiles. No public name was removed. Histories saved by 0.4.0, 0.5.0 and 0.5.1 open and go on.

## For 0.5.1, on 30 December 2026

On Solana's public server only. No provider's server was used, paid or free.

- **Reading transactions:** 1,166 from two new mainnet blocks read the same as with Solana's own code, and so did 20,000 damaged ones wherever both accept them (`tools/compare.py`).
- **Trades:** 458 new ones in 402 mainnet transactions, all 13 venues included (`tools/trade_check.py`). It disputes one, and the trade is right: the seller also claimed a pump.fun cashback of 682,375 lamports in the same transaction, and the tool takes that for a part of the sale. One odd Jupiter instruction in a block is not read as a trade.
- **Old trades:** 43 from 2021 to 2023 at Raydium, Orca and Jupiter agree with the balances. Without the depths that servers give today, the saved transactions still give the same depths and trades, except where Solana cut the logs. In 133,747 transactions of old blocks, 113 that succeeded cannot be put together, and 14 of those involve a venue that is read here.
- **Whole blocks:** 20 blocks from 2021 to now have the same 25,648 transactions, in the same order, as the server's own lists. For 282 of them every field was compared with `getTransaction`. The other 25,366 were compared by signature only.
- **v1 limits:** a transfer and an account opening pass on a simulation with exactly the measured limits, and fail with one unit or one byte less. 40 whole v1 messages are built as solders does.
- **Shown amounts:** 21,737 made-up cases give the same text as Token-2022's own Rust code wherever this gives an amount. 33 real accounts of 15 tokens, 7 of them stock tokens, show the same as `getTokenAccountBalance`. A token that adds interest was only tried with made-up mints.
- **Money beside trades:** for three wallets with 35, 87 and 171 transactions, trades, other money and network fees add up to the SOL that they have, to the lamport. A fourth traded again before it could be compared. For USDC and USDT there was no wallet that still held some and could be compared. 3,000 made-up histories agree with a second program.
- **The wallet report:** every number is the same as in a second program for 500 made-up histories and four real wallets.
- **Refusals:** pretend servers that answer as Chainstack, QuickNode, Alchemy, Triton and Helius document it. A real used-up quota was not tried.
- **Yellowstone:** 285 trades in 342 mainnet transactions from a pretend server, through 6 drops, connections cut at 16 chosen places, servers that keep 100 or 150 slots, pings without slots, short faults and wrong slot numbers. **It was not run against any provider's server.**
- **0.5.0's own examples, report and README code** compile and pass unchanged, and no public name was removed or changed. Histories saved by 0.4.0 and 0.5.0 open.
- **Not checked again:** anything with Helius, such as the quick history and the comparison of trades.

## For 0.5.0, on 29 and 30 December 2026

- 1,768 transactions from two new mainnet blocks read the same as with Solana's own code.
- 1,325 trades in 1,415 new mainnet transactions, every venue included, went through `tools/trade_check.py`, and it found no wrong trade. For one transaction it could not prove the balances, because a token's tax was collected and the account closed in the same transaction.
- v1 messages with 64, 65 and 96 accounts are built as solders does, and ones with 128 accounts or over 4,096 bytes are read as it writes them.
- **The report:** every number is the same as in a second program, [`tools/report_check.py`](../tools/report_check.py), for 500 made-up histories and for two real wallets with 27 and 390 transactions. All 303 token accounts of those two end at what the chain says they hold.
- **The quick history gives the same as the other way** on a pretend server that fails, leaves things out and sends too much. **Against Helius** it was used on two real wallets with 32 and 394 transactions: every transaction, trade and profit was the same as when read the other way from Solana's own server.
- **Yellowstone on Helius's devnet server:** an account that changes in every slot was followed for 106 slots in a row, with none missed or repeated, and a wrong token was refused with a clear error. No trades came there, and it was not tried on mainnet or through a drop on a provider's server.

## Before 0.5.0

[`tools/compare.py`](../tools/compare.py) compares every field with Solana's own Rust code, through [solders](https://github.com/kevinheavey/solders):

- **Real transactions:** 1,444 from four mainnet blocks, with no differences. Each one also turns back into the same bytes.
- **Damaged transactions:** two runs of 20,000. The two never disagreed on contents, and this library never accepted one that solders refused. It refuses about 10% that solders accepts, nearly all for leftover bytes.

- **Trades:** 785 in 1,920 mainnet transactions, with [`tools/trade_check.py`](../tools/trade_check.py). It replays every movement of tokens and SOL, proves the replay against the balances the chain recorded, and then finds each trade in it. 222 of them, at least 20 for each venue, are in [`testdata/trades`](../testdata/trades/) for the tests.
- **The same 222 trades against [Helius](https://www.helius.dev)**, an outside service, with [`tools/trade_indexer.py`](../tools/trade_indexer.py). 217 agree: the amounts are equal, or differ by exactly the fees listed here. For 3 of those the tool adds the second part of a pump.fun buy, which Helius leaves out. The other 5 are `multi_hop_swap`s, which Helius does not list, so only the balances prove them. Helius does not confirm which pool was used or how the fees were divided.
- **Orca and Meteora:** 969 trades in the same way, at least 55 for each of the six programs, and at least 24 transactions for each are in the tests. Every fee is what the venue's record says when it is read a second time from its published layout. Helius was asked about 41 of them: it agrees on 31, and does not list the other 10, which are DLMM Pro's.
- **Wallet history:** three wallets of 29, 321 and 2,847 transactions, with 824 trades, by [`tools/history_check.py`](../tools/history_check.py). It follows each of their 138 token accounts from nothing through every change. 137 end at what the chain says they hold, and one had moved since. `unread` names 3 transactions: two go through venues that are not here, and one pays a taxed token twice into one account.
- **Profit:** the same as a second program, [`tools/profit_check.py`](../tools/profit_check.py), on those wallets and on 3,000 made-up histories.
- **New coins:** in two runs of 4 minutes on mainnet, through 13 forced drops, 393 launches and 2 moves came, which is all that the chain has, each once. The ones that did not come live were fetched.
- **Yellowstone:** 183 trades in 144 mainnet transactions, sent by a server that uses the project's own messages, came once each and in order through 6 forced drops, and with a server that failed when asked to go on. Where the server could not go on, every trade that was lost was in a `Gap`: [`tools/yellowstone_check.py`](../tools/yellowstone_check.py).
- **Token-2022:** 401 mainnet mints and 120 made-up mints and accounts read the same as Token-2022's own Rust code, and 564 fees come to the same.
- **Healing streams:** 2,000 pretend chains with random drops, refusals, failed requests and news left out. Every transaction came exactly once.

The tests also compare built messages, lookup tables, derived addresses, token accounts and mints with solders. The test data comes from the scripts in [`tools/`](../tools/).
