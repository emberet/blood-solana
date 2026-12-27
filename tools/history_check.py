"""Checks a wallet's saved history against other sources.

    blood run examples.history.main -- WALLET trades.csv history.txt
    python3 tools/history_check.py history.txt            # against the balances of today
    python3 tools/history_check.py history.txt --helius   # and against Helius's list of transactions

The first check follows every token account from nothing through each change to the end, which must be
what the chain says it holds now. Nothing that moved a token can be missing or counted twice then. It
also adds up the trades of each transaction, which must be exactly what the wallet's tokens changed by.

The second asks Helius for the wallet's transactions, those of its token accounts included, and
compares the two lists. It asks for a Helius API key, which a free account has. The key is not shown,
printed or saved. Helius only knows who owned a token account since December 2022.
"""
import collections, getpass, json, sys, time, urllib.error, urllib.parse, urllib.request

URL = "https://api.mainnet-beta.solana.com"
TOKENS = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

def fetch(url, body=None):
    request = urllib.request.Request(url, body and json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "rpc-client"})
    for wait in range(12):
        try:
            with urllib.request.urlopen(request, timeout=60) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504): raise SystemExit(f"the server answered {e.code}")  # the address can hold a key
            time.sleep(float(e.headers.get("Retry-After") or 0) + wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError): time.sleep(1 + wait)
    raise SystemExit("the server keeps refusing")

def rpc(method, params):
    reply = fetch(URL, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "error" in reply: raise SystemExit(f"{method}: {reply['error']}")
    return reply["result"]

lines = [l.split("\t") for l in open(sys.argv[1]).read().splitlines()]
wallet = lines[1][1]; transactions = {}; changes = collections.defaultdict(list); trades = collections.Counter(); moved = collections.defaultdict(collections.Counter); traded = collections.defaultdict(collections.Counter); last = None
for l in lines:
    if l[0] == "transaction":
        if l[1] in transactions: raise SystemExit(f"{l[1]} is there twice")
        last = l[1]; transactions[last] = (int(l[2]), l[5])
    if l[0] == "change": moved[last][l[2]] += int(l[4]) - int(l[3])
    if l[0] == "change": changes[l[1]].append((transactions[last][0], int(l[3]), int(l[4]), l[2], last))
    if l[0] == "trade": trades[l[1]] += 1; traded[last][l[3]] -= int(l[4]); traded[last][l[5]] += int(l[6])
kinds = collections.Counter(k for _, k in transactions.values())
print(f"{wallet}: {len(transactions)} transactions ({dict(kinds)}), {sum(trades.values())} trades in them"); wrong = 0

SOL = "So11111111111111111111111111111111111111112"; same = other = 0
for s, sums in traded.items():
    for mint in {m for m in sums if m != SOL and (sums[m] or moved[s][m])}:
        if sums[mint] == moved[s][mint]: same += 1
        else: other += 1; print(f"  {s}: traded {sums[mint]} of {mint}, and the wallet's changed by {moved[s][mint]}")
print(f"{same} of {same + other} token amounts in trades are exactly what the wallet gained or lost")

def follows(steps):
    """The amount after all of these changes, taking ones of the same slot in the order that fits."""
    held, steps = 0, sorted(steps, key=lambda s: s[0])
    while steps:
        fits = [s for s in steps if s[0] == steps[0][0] and s[1] == held]
        if not fits: return None, steps[0]
        # of several that fit, one after which another one fits
        pick = next((s for s in fits if any(o is not s and o[0] == s[0] and o[1] == s[2] for o in steps)), fits[0])
        held = pick[2]; steps.remove(pick)
    return held, None

now = {}
for program in TOKENS:
    for a in rpc("getTokenAccountsByOwner", [wallet, {"programId": program}, {"encoding": "jsonParsed", "commitment": "finalized"}])["value"]:
        now[a["pubkey"]] = int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"])
right = 0
for account, steps in changes.items():
    end, broken = follows(list(steps))
    if broken: wrong += 1; print(f"  {account}: something is missing before {broken[4]}")
    elif end != now.get(account, 0):
        # it may have moved since the history was read
        newest = rpc("getSignaturesForAddress", [account, {"limit": 1}])
        if newest and newest[0]["signature"] not in transactions: print(f"  {account}: has moved since, not compared")
        else: wrong += 1; print(f"  {account}: ends at {end}, and the chain says {now.get(account, 0)}")
    else: right += 1
for account, amount in now.items():
    if account not in changes and amount: wrong += 1; print(f"  {account}: holds {amount}, and no change of it is known")
print(f"{right} of {len(changes)} token accounts end at what the chain says they hold now")

if "--helius" in sys.argv:
    key = getpass.getpass("Helius API key (not shown): ").strip(); theirs = {}; before = None
    while True:
        query = {"api-key": key, "token-accounts": "all", "limit": 100} | ({"before-signature": before} if before else {})
        page = fetch(f"https://mainnet.helius-rpc.com/v0/addresses/{wallet}/transactions?" + urllib.parse.urlencode(query))
        if not page: break
        for t in page: theirs[t["signature"]] = t["slot"]
        before = page[-1]["signature"]; print(f"  Helius: {len(theirs)}", end="\r", flush=True); time.sleep(0.6)
    end = max(s for s, _ in transactions.values())
    extra = [s for s, slot in theirs.items() if s not in transactions and slot <= end]
    ours = [s for s in transactions if s not in theirs]
    print(f"Helius lists {len(theirs)}. {len(extra)} of them are not in the history, and it lacks {len(ours)} that are."); wrong += len(extra)
    for s in extra[:20]: print("  only Helius:", s)
    for s in ours[:20]: print("  only the history:", s, transactions[s][1])
print("nothing is wrong" if not wrong else f"{wrong} to look at"); sys.exit(1 if wrong else 0)
