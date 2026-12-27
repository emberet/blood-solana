"""Compares the saved trades with what Helius, an outside service, reads in the same transactions.

    python3 tools/trade_indexer.py testdata/trades

The first run asks for a Helius API key, which a free account has, and saves Helius's answers in
testdata/trades/helius.json. The key is not shown, printed or saved. Later runs use the saved
answers, and ask for a key only if there are transactions that Helius was not asked about.

Helius gives the amounts the venue reports, not what a wallet paid and got. So an amount must be
equal to ours, or differ by exactly all the fees that this library lists for the trade in that token.

Some things are missing from Helius's answers, and are told apart from real differences by looking at
the transaction itself:

- the second part of a pump.fun buy that takes the last coins on a curve. It has a record of its own,
  and the two parts must add up to our amounts.
- PumpSwap's multi_hop_swap, which is not listed at all, and Meteora's DLMM Pro, which is listed only
  inside a Jupiter route.
- a referral fee that a trader paid to their own account. The transaction must have a payment of
  exactly the difference, in that token, between an account of the pool or the trader and the trader's.

Needs `pip install solders`.
"""
import collections, getpass, glob, json, os, sys, urllib.error, urllib.parse, urllib.request
from trade_check import Replay

folder = sys.argv[1]; saved = os.path.join(folder, "helius.json")
trades = collections.defaultdict(list)
for line in open(os.path.join(folder, "expected.tsv")):
    s, slot, venue, pool, trader, a, x, b, y, fees = line.rstrip("\n").split("\t")
    trades[s].append(dict(venue=venue, trader=trader, a=a, x=int(x), b=b, y=int(y), fees=[(k, m, int(n)) for k, m, n in (f.split(":") for f in fees.split(",") if f != "-")]))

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

answers = json.load(open(saved)) if os.path.exists(saved) else {}
wanted = sorted(s for s in trades if s not in answers)
if wanted:
    print(f"Helius has not been asked about {len(wanted)} of {len(trades)} transactions.")
    key = getpass.getpass("Helius API key (not shown, or just Enter to compare the others): ").strip()
    for i in range(0, len(wanted) if key else 0, 100):
        reply = ask(wanted[i:i + 100], key)
        for r in reply if isinstance(reply, list) else next(v for v in reply.values() if isinstance(v, list)):
            answers[r["signature"]] = {"status": r.get("parserStatus"), "swaps": list(summaries(r.get("parsed") or {}))}
        json.dump(answers, open(saved, "w"), indent=0, sort_keys=True)
    if key: print("saved", saved)
    trades = {s: list_ for s, list_ in trades.items() if s in answers}

SOL = {"So11111111111111111111111111111111111111112", "11111111111111111111111111111111", "SOL"}
same = lambda p, q: p == q or (p in SOL and q in SOL)

# the first 8 bytes of SHA-256("event:PostCompleteBuyEvent") and of SHA-256("global:multi_hop_swap")
SECOND_PART, MULTI_HOP = bytes([111, 176, 109, 139, 49, 108, 213, 251]), bytes([43, 100, 73, 19, 233, 246, 111, 148])

def agrees(t, spent, bought):
    """Whether two amounts are ours, or ours without all the fees in that token."""
    fees = lambda mint: sum(n for _, m, n in t["fees"] if m == mint)
    return t["x"] - spent in (0, fees(t["a"])) and bought - t["y"] in (0, fees(t["b"]))

second, multi_hop, replays = collections.defaultdict(list), set(), {}
for path in glob.glob(os.path.join(folder, "*.jsonl")):
    for line in open(path):
        replay = Replay(json.loads(line)["result"]); replays[replay.signature] = replay
        for _, _, _, data in replay.steps:
            # two tags, four keys and the time come before the coins bought and what they cost
            if data[8:16] == SECOND_PART: second[replay.signature].append([int.from_bytes(data[at:at + 8], "little") for at in (160, 152)])
            if data[:8] == MULTI_HOP: multi_hop.add(replay.signature)

def paid_to_self(s, t, spent, bought):
    """Whether what is left between the amounts is one payment into the trader's own account."""
    for mint, more in ((t["a"], spent - t["x"]), (t["b"], t["y"] - bought)):
        if more > 0 and (t["x"] == spent or t["y"] == bought) and any(m.mint == mint and m.amount == more and replays[s].owner.get(m.dest) == t["trader"] for m in replays[s].moves): return True

score = collections.defaultdict(collections.Counter); bad = 0
for s, list_ in trades.items():
    swaps = (answers.get(s) or {}).get("swaps") or []
    pairs = [(p.get("input_mint"), p.get("in_amount", p.get("input_amount")), p.get("output_mint"), p.get("actual_out_amount", p.get("output_amount"))) for q in swaps for p in [q] + (q.get("inner_swaps") or [])]
    for t in list_:
        near = [(int(p[1]), int(p[3])) for p in pairs if p[1] is not None and p[3] is not None and same(p[0], t["a"]) and same(p[2], t["b"])]
        if any(agrees(t, x, y) for x, y in near): verdict = "agree"
        elif t["venue"] == "pump.fun" and any(agrees(t, x + cost, y + coins) for x, y in near for cost, coins in second[s]): verdict = "agree with the second part that Helius leaves out"
        elif any(paid_to_self(s, t, x, y) for x, y in near): verdict = "agree without the referral fee that came back"
        elif t["venue"] == "Meteora DLMM Pro": verdict = "not in Helius's answer, which leaves out DLMM Pro"
        elif not near and t["venue"] == "PumpSwap" and s in multi_hop: verdict = "not in Helius's answer, which leaves out multi_hop_swap"
        else:
            verdict = "DIFFER" if near else "MISSING from Helius's answer"; bad += 1
            print(f"{s} {t['venue']}: ours {t['x']} -> {t['y']}, Helius {near or 'nothing'}")
        score[t["venue"]][verdict] += 1
for venue, c in score.items(): print(f"{venue:18}", ", ".join(f"{n} {k}" for k, n in c.most_common()))
print("nothing is wrong" if not bad else f"{bad} to look at"); sys.exit(1 if bad else 0)
