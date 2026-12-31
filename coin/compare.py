#!/usr/bin/env python3
"""Compares the coin check with a second source, on live mainnet coins. `coins.txt` has one address on each line.

The page's server is asked for each coin's accounts, and coin.wasm reads them. What it says is compared with
how Solana's own server parses the same mints (`jsonParsed`), and with a separate reading here of the
Metaplex and pump.fun accounts that Solana's server gives. Addresses come from `solders`, not from the library.

    pip install solders && sh coin/build.sh && python3 coin/compare.py coins.txt
"""
import base64, collections, json, struct, subprocess, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from solders.pubkey import Pubkey

NODE, SOLANA = "https://node.bloodclient.app/state/rpc", "https://api.mainnet-beta.solana.com"
PUMP = Pubkey.from_string("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P")
FEES = Pubkey.from_string("pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ")
META = Pubkey.from_string("metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s")
CLOCK = "SysvarC1ock11111111111111111111111111111111"
NOBODY = "11111111111111111111111111111111"
STALE = set()

def rpc(url, method, params):
    for k in range(9):
        try:
            q = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"content-type": "application/json", "user-agent": "coin-compare"})
            r = json.load(urllib.request.urlopen(q, timeout=40))
            if "result" in r: return r["result"]
            why = r
            stale = r["error"].get("data", {}).get("staleAccounts") if r["error"].get("code") == -32016 else None
            if stale:
                # as `settle` in page/reader.js: the clock stands in for what the server is still working out
                STALE.update(stale); params = [[CLOCK if k in stale else k for k in params[0]], params[1]]; continue
        except Exception as e: why = e
        time.sleep(1 + 2 * k)
    raise SystemExit(f"{url}: {why}")

def many(url, keys, encoding):
    parts = [keys[i:i + 100] for i in range(0, len(keys), 100)]
    ask = lambda p: rpc(url, "getMultipleAccounts", [p, {"encoding": encoding, "commitment": "finalized"}])["value"]
    with ThreadPoolExecutor(3) as pool: return dict(zip(keys, (a for part in pool.map(ask, parts) for a in part)))

def pda(word, mint, program, *more): return str(Pubkey.find_program_address([word, *more, bytes(Pubkey.from_string(mint))], program)[0])
def raw(a): return base64.b64decode(a["data"][0])
def key(b): return None if b == bytes(32) else str(Pubkey(b))

def metaplex(a):
    d = raw(a); at, texts = 65, []
    for _ in range(3):
        n, = struct.unpack_from("<I", d, at); texts.append(d[at + 4:at + 4 + n].rstrip(b"\0").decode()); at += 4 + n
    at += 2; some = d[at]; at += 1
    if some: at += 4 + 34 * struct.unpack_from("<I", d, at)[0]
    return texts[0], texts[1], key(d[1:33]) if d[at + 1] else None

def expected(mint, parsed, named, curve, epoch):
    i = parsed["data"]["parsed"]["info"]; x = {e["extension"]: e.get("state") for e in i.get("extensions", [])}
    out = {"print": i["mintAuthority"], "freeze": i["freezeAuthority"], "take": x.get("permanentDelegate", {}).get("delegate")}
    f = x.get("transferFeeConfig")
    rate = 0
    if f: rate = (f["newerTransferFee"] if epoch >= f["newerTransferFee"]["epoch"] else f["olderTransferFee"])["transferFeeBasisPoints"]
    out["tax"], out["rate"] = f and f["transferFeeConfigAuthority"], rate
    out["pause"] = x.get("pausableConfig", {}).get("authority"); out["paused"] = x.get("pausableConfig", {}).get("paused", False)
    out["hook"] = x.get("transferHook", {}).get("authority"); out["program"] = x.get("transferHook", {}).get("programId")
    out["frozen"] = x.get("defaultAccountState", {}).get("accountState") == "frozen"
    out["supply"], out["decimals"] = i["supply"], i["decimals"]
    m = x.get("tokenMetadata"); where = x.get("metadataPointer", {}).get("metadataAddress")
    if m and (where in (None, mint)): out["names"] = (m["name"], m["symbol"], m["updateAuthority"])
    else: out["names"] = metaplex(named) if named and named["owner"] == str(META) else None
    out["pump"] = "no"; out["maker"] = None
    if curve and curve["owner"] == str(PUMP):
        d = raw(curve); out["pump"] = "yes"
        first = key(d[174:206]) if len(d) >= 206 else None
        now = key(d[49:81]) if len(d) >= 81 else None
        own = now == pda(b"sharing-config", mint, FEES) or (len(d) > 124 and d[124] == 1)
        out["maker"] = first or (None if own else now)
    return out

def main():
    coins = open(sys.argv[1]).read().split()
    where = {m: (m, pda(b"metadata", m, META, bytes(META)), pda(b"bonding-curve", m, PUMP)) for m in coins}
    keys = [CLOCK] + [k for w in where.values() for k in w]
    with ThreadPoolExecutor(3) as pool:
        a, b, c = (pool.submit(many, *q) for q in [(NODE, keys, "base64"), (SOLANA, keys, "base64"), (SOLANA, coins, "jsonParsed")])
        node, sol, parsed = a.result(), b.result(), c.result()
    epoch = struct.unpack_from("<Q", raw(sol[CLOCK]), 16)[0]
    lines = "\n".join(json.dumps({"coin": m, "reply": {"result": {"context": {"slot": 1}, "value": [node[k] for k in (*where[m], CLOCK)]}}}) for m in coins)
    got = [json.loads(l) for l in subprocess.run(["node", "coin/read_lines.mjs"], input=lines, capture_output=True, text=True, check=True).stdout.splitlines()]
    bad, seen = [], collections.Counter()
    for m, g in zip(coins, got):
        for what, k in zip(("name", "curve"), where[m][1:]):
            if k in STALE: seen[f"{what} account not given by the server now"] += 1; continue
            if node[m] and (node[k] is None) != (sol[k] is None): bad.append((m, f"{what} account: the server has {'nothing' if node[k] is None else 'one'}, Solana's {'nothing' if sol[k] is None else 'one'}"))
        asked = json.loads(g["ask"]["body"])["params"][0]
        if asked != [*where[m], CLOCK]: bad.append((m, "addresses", asked))
        c = g["check"]
        if parsed[m] is None: seen["gone at Solana"] += 1; continue
        if m in STALE:
            assert c["problem"] and not c["facts"]; seen["coin not given by the server now"] += 1; continue
        if node[m] is None:
            # it may only be behind: that is counted, and the page says it
            assert c["problem"] and c["time"]; seen["not at the server yet"] += 1; continue
        if c["problem"]: bad.append((m, c["problem"])); continue
        e = expected(m, parsed[m], sol[where[m][1]], sol[where[m][2]], epoch)
        if where[m][1] in STALE and not c["name"]: e["names"] = None
        if where[m][2] in STALE: e["pump"], e["maker"] = "unread", None
        f = {x["key"]: x for x in c["facts"]}
        yes = {"print": e["print"], "freeze": e["freeze"] or e["frozen"], "take": e["take"], "tax": e["tax"] or e["rate"], "pause": e["pause"] or e["paused"], "hook": e["hook"] or e["program"], "rename": e["names"] and e["names"][2]}
        for k in yes:
            want = "unread" if k == "rename" and not e["names"] else "yes" if yes[k] else "no"
            if f[k]["answer"] != want: bad.append((m, k, f[k]["answer"], want))
            who = e["names"] and e["names"][2] if k == "rename" else e[k]
            if f[k]["who"] != who: bad.append((m, k, f[k]["who"], who))
            seen[f"{k} {want}"] += 1
        if e["rate"] and f"{e['rate'] / 100:g}%" not in f["tax"]["detail"]: bad.append((m, "rate", f["tax"]["detail"], e["rate"]))
        if e["names"] and (c["name"], c["symbol"]) != e["names"][:2]: bad.append((m, "name", c["name"], e["names"]))
        if (c["maker"]["from_pump"], c["maker"]["who"]) != (e["pump"], e["maker"]): bad.append((m, "maker", c["maker"], e["pump"], e["maker"]))
        seen["pump.fun with a maker" if e["maker"] else f"pump.fun {e['pump']}"] += 1
        whole = int(e["supply"]) / 10 ** e["decimals"]
        if whole and abs(float(c["supply"]) / whole - 1) > 1e-9: seen["supply moved between the two answers"] += 1
        for n in c["notes"]: seen["note: " + n[:30]] += 1
    print(len(coins), "coins,", len(bad), "differences")
    for k, n in sorted(seen.items()): print(f"  {n:5} {k}")
    for x in bad[:40]: print("  DIFFERS", *x)
    sys.exit(bool(bad))
if __name__ == "__main__": main()
