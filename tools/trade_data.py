"""Makes testdata/trades: real mainnet transactions with trades, and what this library reads in them.

    blood build examples.trades.main -o /tmp/trades
    python3 tools/trade_data.py fetch /tmp/raw                          # download recent ones
    python3 tools/trade_data.py pick /tmp/trades /tmp/raw testdata/trades  # choose, check and save

`pick` takes at least 20 for each venue and as many different kinds as it finds: instructions,
directions, token programs, fees and routes. It leaves out a transaction unless `trade_check.py` proves every
trade against the balances the chain recorded. A venue that has a file already keeps it. Needs
`pip install solders`.
"""
import collections, concurrent.futures, glob, gzip, json, os, subprocess, sys, time, urllib.error, urllib.request
import trade_check as check

URL, EACH = "https://api.mainnet-beta.solana.com", 24
FILES = {"pump.fun": "pump_fun", "PumpSwap": "pump_swap", "Raydium AMM v4": "raydium_amm", "Raydium CPMM": "raydium_cpmm",
         "Raydium CLMM": "raydium_clmm", "Raydium LaunchLab": "raydium_launchlab", "Jupiter": "jupiter",
         "Orca Whirlpool": "orca_whirlpool", "Meteora DLMM": "meteora_dlmm", "Meteora DLMM Pro": "meteora_dlmm_pro",
         "Meteora DAMM v2": "meteora_damm_v2", "Meteora DAMM v1": "meteora_damm_v1", "Meteora DBC": "meteora_dbc"}

def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    headers = {"Content-Type": "application/json", "Accept-Encoding": "gzip", "User-Agent": "rpc-client"}
    for wait in range(1, 10):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=40) as r:
                data = r.read(); return json.loads(gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data)
        except (urllib.error.URLError, TimeoutError, ConnectionError): time.sleep(wait)  # mostly 429, too many requests
    raise SystemExit(f"{method}: the server keeps refusing")

def fetch(folder):
    os.makedirs(folder, exist_ok=True)
    def get(signature):
        path = os.path.join(folder, signature + ".json")
        if not os.path.exists(path):
            reply = rpc("getTransaction", [signature, {"encoding": "base64", "maxSupportedTransactionVersion": 1, "commitment": "finalized"}])
            json.dump(reply, open(path, "w"))
    for program, venue in check.VENUES.items():
        found = [x["signature"] for x in rpc("getSignaturesForAddress", [program, {"limit": 1000, "commitment": "finalized"}])["result"] if not x["err"]]
        with concurrent.futures.ThreadPoolExecutor(3) as pool: list(pool.map(get, found[::max(1, len(found) // 60)]))
        print(venue, "done", flush=True)

def trim(reply):
    """Only the fields that are read, to keep the repository small."""
    r = reply["result"]; m = r["meta"]
    balances = lambda name: [{"accountIndex": b["accountIndex"], "mint": b["mint"], "owner": b.get("owner"),
                              "uiTokenAmount": {"amount": b["uiTokenAmount"]["amount"], "decimals": b["uiTokenAmount"]["decimals"]}} for b in m[name] or []]
    meta = {k: m.get(k) for k in ("err", "fee", "innerInstructions", "loadedAddresses", "logMessages", "preBalances", "postBalances")}
    meta |= {"preTokenBalances": balances("preTokenBalances"), "postTokenBalances": balances("postTokenBalances")}
    return {"jsonrpc": "2.0", "result": {"slot": r["slot"], "transaction": r["transaction"], "meta": meta}, "id": 1}

def kinds(replay, trades):
    """What makes this transaction different from others."""
    tokens = {m.mint for m in replay.moves if replay.steps[m.step][1] == check.TOKEN_2022}
    calls = {data[:8].hex() if check.VENUES[p] != "Raydium AMM v4" else data[:1].hex() for _, p, _, data in replay.steps if p in check.VENUES and data[:4] != b"\xe4\x45\xa5\x2e"}
    for t in trades:
        fees = ",".join(sorted({f.split(":")[0] for f in t["fees"].split(",")}))
        sol = "sells SOL" if t["in"] == check.SOL else "gets SOL" if t["out"] == check.SOL else "no SOL"
        yield t["venue"], "call", tuple(sorted(calls)), sol
        yield t["venue"], "fees", fees, sol
        yield t["venue"], "token-2022", bool({t["in"], t["out"]} & tokens), sol
        yield t["venue"], "trades", len(trades), t["in"] == t["out"], t["pool"] == "-"

def pick(program, folders, target):
    files = {os.path.basename(f)[:-5]: f for folder in folders for f in sorted(glob.glob(folder + "/*.json"))}
    trades = check.read_trades(program, list(files.values())); chosen = collections.defaultdict(list); known = collections.Counter()
    candidates = []
    for signature in sorted(trades):
        reply = json.load(open(files[signature])); replay = check.Replay(reply["result"]); wrong, how = check.check(replay, trades[signature])
        if wrong or any(k.startswith("not read") for k in how): print(f"left out {signature}: {wrong or dict(how)}"); continue
        text = json.dumps(trim(reply), separators=(",", ":")); candidates.append((len(text), signature, text, set(kinds(replay, trades[signature]))))
    candidates.sort()  # small ones first
    wanted = {v: n for v, n in FILES.items() if not os.path.exists(f"{target}/{n}.jsonl")}
    for venue in wanted:
        mine = [c for c in candidates if any(t["venue"] == venue for t in trades[c[1]])]
        for c in mine:  # first every new kind, then small ones up to the number wanted
            if any(k[0] == venue and not known[k] for k in c[3]): chosen[venue].append(c); known.update(c[3])
        for c in mine:
            if len(chosen[venue]) >= EACH: break
            if c not in chosen[venue]: chosen[venue].append(c)
        if len(chosen[venue]) < 20: raise SystemExit(f"only {len(chosen[venue])} for {venue}")
    os.makedirs(target, exist_ok=True)
    for venue, name in wanted.items():
        open(f"{target}/{name}.jsonl", "w").write("".join(c[2] + "\n" for c in chosen[venue]))
        print(f"{venue}: {len(chosen[venue])} transactions, {sum(len(c[2]) for c in chosen[venue]) // 1024} KiB")
    saved = [f"{target}/{name}.jsonl" for name in FILES.values()]
    text = subprocess.run([program, "--saved"] + saved, capture_output=True, text=True, check=True).stdout
    open(f"{target}/expected.tsv", "w").write("".join(sorted(set(text.splitlines(True)))))

if __name__ == "__main__":
    if sys.argv[1] == "fetch": fetch(sys.argv[2])
    else: pick(sys.argv[2], sys.argv[3:-1], sys.argv[-1])
