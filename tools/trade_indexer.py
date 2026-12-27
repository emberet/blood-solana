"""Compares the saved trades with what Helius, an outside service, reads in the same transactions.

    python3 tools/trade_indexer.py testdata/trades

The first run asks for a Helius API key, which a free account has, and saves Helius's answers in
testdata/trades/helius.json. The key is not shown, printed or saved. Later runs use the saved
answers and need no key.

Helius gives the amounts the venue reports, not what a wallet paid and got, so an amount may differ
from ours by fees. Each difference must be exactly fees that this library lists for the trade.
"""
import collections, getpass, itertools, json, os, sys, urllib.error, urllib.parse, urllib.request

folder = sys.argv[1]; saved = os.path.join(folder, "helius.json")
trades = collections.defaultdict(list)
for line in open(os.path.join(folder, "expected.tsv")):
    s, slot, venue, pool, trader, a, x, b, y, fees = line.rstrip("\n").split("\t")
    trades[s].append(dict(venue=venue, a=a, x=int(x), b=b, y=int(y), fees=[(k, m, int(n)) for k, m, n in (f.split(":") for f in fees.split(",") if f != "-")]))

def ask(signatures, key):
    url = "https://mainnet.helius-rpc.com/v1/parsed-events/transactions?" + urllib.parse.urlencode({"api-key": key})
    body = json.dumps({"transactions": signatures, "commitment": "finalized"}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "rpc-client"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e: raise SystemExit(f"Helius answered {e.code}: {e.read(300).decode(errors='replace').replace(key, '[key]')}")
    except urllib.error.URLError as e: raise SystemExit(f"cannot reach Helius: {str(e.reason).replace(key, '[key]')}")

def summaries(x):
    """Every swap summary in an answer, whole routes and single instructions."""
    if isinstance(x, dict):
        if x.get("type") == "swap" and isinstance(x.get("parsedData"), dict): yield x["parsedData"]
        for v in x.values(): yield from summaries(v)
    elif isinstance(x, list):
        for v in x: yield from summaries(v)

if not os.path.exists(saved):
    key = getpass.getpass("Helius API key (not shown): ").strip(); answers = {}
    if not key: raise SystemExit("no key given")
    wanted = sorted(trades)
    for i in range(0, len(wanted), 100):
        reply = ask(wanted[i:i + 100], key)
        for r in reply if isinstance(reply, list) else next(v for v in reply.values() if isinstance(v, list)):
            swaps = list(summaries(r.get("parsed") or {}))
            answers[r["signature"]] = {"status": r.get("parserStatus"), "swaps": swaps}
    json.dump(answers, open(saved, "w"), indent=0, sort_keys=True); print("saved", saved)

SOL = {"So11111111111111111111111111111111111111112", "11111111111111111111111111111111", "SOL"}
same = lambda p, q: p == q or (p in SOL and q in SOL)

def agrees(ours, theirs, fees, mint):
    """Whether two amounts are equal, or differ by some of the fees in that token."""
    amounts = [n for k, m, n in fees if m == mint]
    return any(abs(ours - theirs) == sum(c) for n in range(len(amounts) + 1) for c in itertools.combinations(amounts, n))

answers = json.load(open(saved)); score = collections.defaultdict(collections.Counter)
for s, list_ in trades.items():
    swaps = (answers.get(s) or {}).get("swaps") or []
    pairs = [(p.get("input_mint"), p.get("in_amount", p.get("input_amount")), p.get("output_mint"), p.get("actual_out_amount", p.get("output_amount"))) for q in swaps for p in [q] + (q.get("inner_swaps") or [])]
    for t in list_:
        near = [p for p in pairs if p[1] is not None and p[3] is not None and same(p[0], t["a"]) and same(p[2], t["b"])]
        if any(agrees(t["x"], int(p[1]), t["fees"], t["a"]) and agrees(t["y"], int(p[3]), t["fees"], t["b"]) for p in near): verdict = "agree"
        elif near: verdict = "DIFFER"; print(f"{s} {t['venue']}: ours {t['x']} -> {t['y']}, Helius {near[0][1]} -> {near[0][3]}")
        else: verdict = "Helius shows no such swap"
        score[t["venue"]][verdict] += 1
for venue, c in score.items(): print(f"{venue:18}", ", ".join(f"{n} {k}" for k, n in c.most_common()))
sys.exit(1 if any(c["DIFFER"] for c in score.values()) else 0)
