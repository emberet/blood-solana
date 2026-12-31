# Coin check

A page where someone pastes a Solana coin and sees who can print more, freeze, take, tax or pause it, and who made it if it came from pump.fun. It lists facts, gives no score, and never says that a coin is safe.

Below that are the largest holders and what connects them, and a button that shows changes live, for ten minutes at most.

The same field takes a wallet: the page then shows its SOL, where its SOL came from, and the coins it holds, with what others can do to each, and a button that checks one.

It is plain files with no server of its own. The visitor's browser asks one Solana server for four accounts in one request, for the holders in three or four more, and for a wallet in three more, and blood-solana's core, built as WebAssembly, reads the replies.

```sh
sh coin/build.sh                          # makes page/coin.wasm. Needs Blood and wasm-ld
blood test coin                           # no network
node coin/page_check.mjs                  # the page in a browser, on the real server. Needs Playwright
python3 coin/compare.py coins.txt         # against Solana's own server. Needs `pip install solders`
node coin/compare_wallets.mjs WALLET...    # wallets against Solana's own server
node coin/compare_holders.mjs COIN...      # largest holders against Solana's own server
```

Then serve `page/` from any static host. [bloodsolana.com](https://bloodsolana.com) uses the same `coin.wasm` with a design of its own, and `page/` is a plain page to start from. `page/_headers` has the security headers in Cloudflare's format.

**The server** is in `page/settings.js`, and once more in `page/_headers`. It is Blood Client's node, which needs no key. Another one has to answer browsers from any site, which Solana's own public server does not.

## Limits

- **It trusts one server.** A server that lies or lacks something shows up as a wrong or missing fact. The page tells how old the answer is.
- **New coins can be missing for a few minutes**, because the node was up to about five minutes behind when this was tested.
- **A busy coin can be missing for some minutes.** The node gives no answer for an account that it is still working out: about 1 in 17 pump.fun coins and their records in one test. The page then says so, and still shows the rest of a wallet.
- **A wallet's list** has up to 250 coins, and tells how many more there are. They are the page's pick by dollars and SOL first, and not by worth, because it knows no prices. Staked SOL, compressed NFTs and coins that are lent or in a pool are not in it. The node lists no wallet with more than 50,000 accounts.
- **The maker** is known only for pump.fun, and is what pump.fun recorded. Where a coin shares its creator fee and is older than that record, the page names nobody.
- **The largest holders** are the 20 accounts that the server names, added up for each owner. An owner is called a program if its account belongs to one, or if nobody can have a key for the address.
- **Where SOL came from** is `blood_getFundingAncestry`, a method that only this server has. Its record begins about 29 December 2026 and has gaps: for 2 of 39 wallets, Solana's own server had an earlier arrival. Amounts are rounded to about seven digits. The page therefore says "earliest on record" and never "first".
- **A link between holders** is SOL from the same wallet, up to three steps back. It is not proof of anything: exchanges and apps feed thousands of strangers. The page tells when the sender fed 20 or more other wallets. No link found doesn't mean there is none.
- **Live changes** come in batches: the server works out all accounts about once every minute or two, and then sends each one that is different. What came and went in between is not shown. A change says what an account holds now, and by how much that changed only for the largest accounts and those that the page saw before. They don't say who traded with whom or at what price. A very busy coin has more changes than are shown.
- **It does not look at** prices, pools, or who is behind an address. It names Token-2022 features that it does not read.
- Blood Client publishes no request limit, terms or promise to stay up. Requests count against each visitor and not against the page.
