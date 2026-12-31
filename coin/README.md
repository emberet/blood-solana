# Coin check

A page where someone pastes a Solana coin and sees who can print more, freeze, take, tax or pause it, and who made it if it came from pump.fun. It lists facts, gives no score, and never says that a coin is safe.

The same field takes a wallet: the page then shows its SOL and the coins it holds, with what others can do to each, and a button that checks one.

It is plain files with no server of its own. The visitor's browser asks one Solana server for four accounts in one request, and for a wallet in two more, and blood-solana's core, built as WebAssembly, reads the replies.

```sh
sh coin/build.sh                          # makes page/coin.wasm. Needs Blood and wasm-ld
blood test coin                           # no network
node coin/page_check.mjs                  # the page in a browser, on the real server. Needs Playwright
python3 coin/compare.py coins.txt         # against Solana's own server. Needs `pip install solders`
node coin/compare_wallets.mjs WALLET...    # wallets against Solana's own server
```

Then serve `page/` from any static host. `page/_headers` has the security headers in Cloudflare's format.

**The server** is in `page/settings.js`, and once more in `page/_headers`. It is Blood Client's node, which needs no key. Another one has to answer browsers from any site, which Solana's own public server does not.

## Limits

- **It trusts one server.** A server that lies or lacks something shows up as a wrong or missing fact. The page tells how old the answer is.
- **New coins can be missing for a few minutes**, because the node was up to about five minutes behind when this was tested.
- **A busy coin can be missing for some minutes.** The node gives no answer for an account that it is still working out: about 1 in 17 pump.fun coins and their records in one test. The page then says so, and still shows the rest of a wallet.
- **A wallet's list** has up to 250 coins, and tells how many more there are. They are the page's pick by dollars and SOL first, and not by worth, because it knows no prices. Staked SOL, compressed NFTs and coins that are lent or in a pool are not in it. The node lists no wallet with more than 50,000 accounts.
- **The maker** is known only for pump.fun, and is what pump.fun recorded. Where a coin shares its creator fee and is older than that record, the page names nobody.
- **It does not look at** prices, holders, pools, or who is behind an address. It names Token-2022 features that it does not read.
- Blood Client publishes no request limit, terms or promise to stay up. Requests count against each visitor and not against the page.
