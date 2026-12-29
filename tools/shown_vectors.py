"""Makes testdata/shown_real.tsv: real token accounts, and how Solana's own server shows their amounts.

    python3 tools/shown_vectors.py testdata/shown_real.tsv ACCOUNT [ACCOUNT ...]

It saves the accounts' mints and the chain's clock from one request, and then what `getTokenAccountBalance`
says of each account. A factor that changes in between would make the two differ: run it again then.
"""
import base64, sys, time
from trade_data import rpc

path, accounts = sys.argv[1], sys.argv[2:]
CLOCK = "SysvarC1ock11111111111111111111111111111111"
LETTERS = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def base58(data):
    n, out = int.from_bytes(data, "big"), ""
    while n: n, r = divmod(n, 58); out = LETTERS[r] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out

def read(keys):
    time.sleep(1.2)  # the public server is shared
    return [a and a["data"][0] for a in rpc("getMultipleAccounts", [keys, {"encoding": "base64", "commitment": "finalized"}])["result"]["value"]]

mint_of = {a: base58(base64.b64decode(d)[:32]) for a, d in zip(accounts, read(accounts)) if d}
mints = sorted(set(mint_of.values()))
*datas, clock = read(mints + [CLOCK])
rows = [("clock", clock)] + [("mint", m, d) for m, d in zip(mints, datas)]
for account, mint in mint_of.items():
    time.sleep(1.2)
    r = rpc("getTokenAccountBalance", [account, {"commitment": "finalized"}])["result"]["value"]
    if r["amount"] != "0": rows.append(("balance", account, mint, r["amount"], r["uiAmountString"]))
open(path, "w").write("".join("\t".join(r) + "\n" for r in rows))
print(len(mints), "mints and", sum(r[0] == "balance" for r in rows), "accounts")
