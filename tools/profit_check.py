"""Works out a wallet's profits a second time, in another way, and compares.

    blood build examples.profit.main -o /tmp/profit
    python3 tools/profit_check.py /tmp/profit history.txt ...     # saved by examples/history.blood
    python3 tools/profit_check.py /tmp/profit --random 2000       # on made-up histories
    python3 tools/profit_check.py /tmp/profit --chain history.txt ...  # and with what the wallet has now

It keeps every unit that came as an interval on a line and lets each sale take the next stretch of it,
instead of a queue of purchases. It also checks that nothing gets lost: all that was paid is in the
cost of something sold, held or gone, all that was got is somewhere, and so is every unit.

The money that moved beside trades has a check of its own: for SOL, USDC and USDT, what trades gave and
took, what came and left beside them, and the network's fees must be what the wallet has now.
With `--chain` that is asked from Solana's public server, or the one in SOLANA_RPC_URL, a request a second. A
wallet's SOL there is its own and all that its token accounts hold, their deposits included. `--chain`
also asks for the fees of failed transactions, one by one, because a history has them only after
`WalletHistory.read_failed_fees`. If it does, each must be the same. It can only compare a wallet that did
nothing since its history was saved, and says so if that is not the case.
"""
import collections, hashlib, itertools, json, os, random, subprocess, sys, tempfile, time as clock, urllib.error, urllib.request

SOL, USDC, USDT = "So11111111111111111111111111111111111111112", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
MONEY = {SOL, USDC, USDT}

def read(path):
    """Each transaction in the order of the file, with ones of a slot in the order their accounts fit."""
    lines = [l.split("\t") for l in open(path).read().splitlines()]; out = []; now = None
    for l in lines:
        if l[0] == "transaction": now = dict(sig=l[1], slot=int(l[2]), time=None if l[3] == "-" else int(l[3]), kind=l[5], trades=[], changes=[], rest=l[6:]); out.append(now)
        elif l[0] == "trade": now["trades"].append((l[3], int(l[4]), l[5], int(l[6])))
        elif l[0] == "change": now["changes"].append((l[1], l[2], int(l[3]), int(l[4])))
    wallet_first = [int(x) for x in next(l for l in lines if l[0] == "list")[4].split(",") if x != "-"]
    place = {k: -n for n, k in enumerate(wallet_first)}  # the list has the newest first
    out = [t | {"at": (t["slot"], place.get(k, 0))} for k, t in enumerate(out) if t["kind"] == "read"]
    return sorted(out, key=lambda t: t["at"]), sum(int(t["rest"][2]) for t in out)

class Line:
    """All units of a token that ever came, one after another. `gone` is where the next sale starts."""
    def __init__(self): self.pieces, self.gone, self.end, self.known = [], 0, 0, {}

    def come(self, units, cost, average):
        if average and cost:
            for p in self.pieces:
                if p["cost"] and p["cost"][0] == cost[0] and p["left"] > 0: p["left"] += units; p["cost"][1] += cost[1]; return
        self.pieces.append(dict(left=units, cost=list(cost) if cost else None))

    def go(self, units):
        """(units, cost) for each piece this takes from, and how many there were not."""
        out = []
        for p in self.pieces:
            n = min(units, p["left"])
            if not n: continue
            cost = None
            if p["cost"]: part = p["cost"][1] * n // p["left"]; p["cost"][1] -= part; cost = (p["cost"][0], part)
            p["left"] -= n; units -= n; out.append((n, cost))
        return out, units

def joined(trades):
    """The trades of one transaction with each route as one: neighbours where the second uses exactly what
    the first brought. A stop in money between two tokens stays, because it tells the price of both. A
    route may only end where it began if that is in money and it went through several tokens."""
    way = [(a, x, b, y, a not in MONEY and b not in MONEY) for a, x, b, y in trades]; k = 0
    while k + 1 < len(way):
        (a, x, b, y, far), (c, z, d, w, far_too) = way[k:k + 2]; far = far or far_too
        fits = b == c and y == z and a != b and c != d and not (b in MONEY and a not in MONEY and d not in MONEY)
        if fits and (a != d or (a in MONEY and far)): way[k:k + 2] = [(a, x, d, w, far)]; k = 0
        else: k += 1
    return [r[:4] for r in way]

def work_out(history, fees, average=False, prices=()):
    lines, table, flags, order = collections.defaultdict(Line), {}, collections.defaultdict(list), []; swaps, rounds = [], []
    def line(m):
        if m not in order: order.append(m)
        return lines[m]
    def row(m, money): return table.setdefault((m, money), dict(paid=0, got=0, sold=0, cost=0, brought=0))
    def counted(m, n, time):
        best = max(((p[1], k, p) for k, p in enumerate(prices) if p[0] == m and time is not None and p[1] <= time), default=None)
        return (SOL, n * best[2][3] // best[2][2]) if best else (m, n)
    def costs(parts):
        sums = {}
        for _, c in parts:
            if c: sums[c[0]] = sums.get(c[0], 0) + c[1]
        return tuple(sums.items())
    def trade(t, a, x, b, y):
        if a in MONEY and b in MONEY: swaps.append((a, x, b, y, t["sig"]))
        elif a in MONEY: c = counted(a, x, t["time"]); l = line(b); row(b, c[0])["paid"] += c[1]; l.come(y, c, average)
        elif b in MONEY:
            money, price = counted(b, y, t["time"]); l = line(a); r = row(a, money); r["got"] += price; parts, short = l.go(x); units = x
            if short: flags[a].append(("not-in-history", short, t["sig"]))
            for n, c in parts:
                got = price * n // units; price -= got; units -= n
                if not c: flags[a].append(("sold-without-cost", n, (money, got), t["sig"]))
                elif c[0] != money: flags[a].append(("sold-for-other-money", n, c, (money, got), t["sig"]))
                else: r["sold"] += n; r["cost"] += c[1]; r["brought"] += got
            if units: flags[a].append(("sold-without-cost", units, (money, price), t["sig"]))
        else:
            parts, short = line(a).go(x)
            if short: flags[a].append(("not-in-history", short, t["sig"]))
            flags[a].append(("sold-for-token", x, b, costs(parts), t["sig"]))
            line(b).come(y, None, average); flags[b].append(("bought-with-token", y, a, t["sig"]))
    beside, totals = [], {m: [0] * 8 for m in (SOL, USDC, USDT)}
    for t in history:
        sums = collections.OrderedDict()
        for a, x, b, y in t["trades"]: sums[a] = sums.get(a, 0) - x; sums[b] = sums.get(b, 0) + y
        rest = collections.OrderedDict()
        for _, m, before, after in t["changes"]: rest[m] = rest.get(m, 0) + after - before
        for m, n in sums.items(): rest[m] = rest.get(m, 0) - n
        # SOL is what all of the wallet's accounts have in lamports, so a change of wrapped SOL is in it already
        before, after, fee = (int(x) for x in t["rest"][:3]); left_over = {m: rest.get(m, 0) for m in (USDC, USDT)} | {SOL: after - before + fee - sums.get(SOL, 0)}
        for m, v in totals.items():
            v[0] += sum(x for a, x, _, _ in t["trades"] if a == m); v[1] += sum(y for _, _, b, y in t["trades"] if b == m); n = left_over[m]
            if n: v[2 if n > 0 else 3] += abs(n); beside.append((m, abs(n), "came" if n > 0 else "left", bool(t["trades"]), t["sig"]))
            if n and t["trades"]: v[4 if n > 0 else 5] += abs(n)
            v[6] += fee if m == SOL else 0; v[7] += after - before if m == SOL else sum(z - y for _, k, y, z in t["changes"] if k == m)
        for m, n in rest.items():
            if n > 0 and m not in MONEY: line(m).come(n, None, average); flags[m].append(("arrived", n, t["sig"]))
        up = [(m, n) for m, n in sums.items() if n > 0]; down = [(m, -n) for m, n in sums.items() if n < 0]
        spent, bought = {a for a, _, _, _ in t["trades"]}, {b for _, _, b, _ in t["trades"]}; way = joined(t["trades"])
        if len(up) == 1 and len(down) == 1 and down[0][0] not in bought and up[0][0] not in spent: trade(t, *down[0], *up[0])
        elif all(a in MONEY or b in MONEY for a, _, b, _ in way):
            for a, x, b, y in way:
                if a == b: rounds.append((a, x, a, y, t["sig"]))
                else: trade(t, a, x, b, y)
        elif all(m in MONEY for m, _ in up + down) and len(up + down) <= 1 and t["trades"][0][0] in MONEY:
            m = t["trades"][0][0]; rounds.append((m, sum(x for a, x, _, _ in t["trades"] if a == m), m, sum(y for _, _, b, y in t["trades"] if b == m), t["sig"]))
        else:
            for m, n in sums.items():
                if m in MONEY: continue
                # the deepest that the running sum goes below nothing is what the wallet had to have before
                down_to = min(itertools.accumulate((d for a, x, b, y in t["trades"] for d in (-x if a == m else 0, y if b == m else 0)), initial=0))
                if down_to < 0:
                    _, short = line(m).go(-down_to)
                    if short: flags[m].append(("not-in-history", short, t["sig"]))
                    flags[m].append(("mixed", -down_to, "went", t["sig"]))
                if n > down_to: line(m).come(n - down_to, None, average); flags[m].append(("mixed", n - down_to, "came", t["sig"]))
        for m, n in rest.items():
            if n < 0 and m not in MONEY:
                parts, short = line(m).go(-n)
                if short: flags[m].append(("not-in-history", short, t["sig"]))
                flags[m].append(("left", -n, costs(parts), t["sig"]))
    rows = {}
    for (m, money), r in table.items():
        held = [p for p in lines[m].pieces if p["cost"] and p["cost"][0] == money and p["left"]]
        rows[m, money] = (r["paid"], r["got"], r["sold"], r["cost"], r["brought"], r["brought"] - r["cost"], sum(p["left"] for p in held), sum(p["cost"][1] for p in held))
    return dict(rows=rows, held={m: sum(p["left"] for p in lines[m].pieces) for m in order}, flags={m: f for m, f in flags.items() if f}, swaps=swaps, rounds=rounds, fees=fees, beside=sorted(beside), money={m: tuple(v) for m, v in totals.items() if m == SOL or any(v)})

def parse(text):
    rows, held, flags, swaps, rounds, fees, beside, money = {}, {}, collections.defaultdict(list), [], [], 0, [], {}
    pair = lambda s: (s.split(" ")[1], int(s.split(" ")[0]))
    pairs = lambda s: () if s == "-" else tuple(pair(x) for x in s.split(","))
    first, *lines = text.splitlines(); assert first.startswith("history\t")
    for l in (l.split("\t") for l in lines):
        if l[0] == "token": rows[l[1], l[2]] = tuple(int(x) for x in l[3:])
        elif l[0] == "held": held[l[1]] = int(l[2])
        elif l[0] == "network-fees": fees = int(l[1])
        elif l[0] == "beside": m, n = pair(l[1]); beside.append((m, n, l[2], l[3] == "with-trade", l[4]))
        elif l[0] == "money": money[l[1]] = tuple(int(x) for x in l[2:])
        elif l[0] in ("exchange", "round-trip"): a, x = pair(l[1]); b, y = pair(l[2]); (swaps if l[0] == "exchange" else rounds).append((a, x, b, y, l[3]))
        else:
            kind, units, more, s = l[2], int(l[3]), l[4], l[5]
            if kind in ("arrived", "not-in-history"): f = (kind, units, s)
            elif kind == "left": f = (kind, units, pairs(more), s)
            elif kind in ("bought-with-token", "mixed"): f = (kind, units, more, s)
            elif kind == "sold-for-token": other, c = more.split(" ", 1); f = (kind, units, other, pairs(c), s)
            elif kind == "sold-without-cost": f = (kind, units, pair(more), s)
            else: a = more.split(" "); f = (kind, units, (a[1], int(a[0])), (a[3], int(a[2])), s)
            flags[l[1]].append(f)
    return dict(rows=rows, held=held, flags=dict(flags), swaps=swaps, rounds=rounds, fees=fees, beside=sorted(beside), money=money)

def balanced(r):
    """What is wrong with the sums, whatever the method."""
    out = []; tokens = set(r["held"])
    for m in tokens:
        f = r["flags"].get(m, []); gone = collections.Counter(); got = collections.Counter()
        for x in f:
            if x[0] in ("left", "sold-for-token"):
                for money, n in x[-2]: gone[money] += n
            if x[0] == "sold-for-other-money": gone[x[2][0]] += x[2][1]; got[x[3][0]] += x[3][1]
            if x[0] == "sold-without-cost": got[x[2][0]] += x[2][1]
        mixed = any(x[0] == "mixed" for x in f)
        for (t, money), v in r["rows"].items():
            if t != m: continue
            if not mixed and v[0] != v[3] + v[7] + gone[money]: out.append(f"{m}: paid {v[0]} {money}, and {v[3]} + {v[7]} + {gone[money]} are accounted for")
            if v[1] != v[4] + got[money]: out.append(f"{m}: got {v[1]} {money}, and {v[4]} + {got[money]} are accounted for")
    for m, (paid, got, came, left, _, _, fees, change) in r["money"].items():
        if got - paid + came - left - fees != change: out.append(f"{m}: {got} - {paid} + {came} - {left} - {fees} is not {change}")
    return out

def compare(program, path, average, prices, name):
    args = [program, path] + (["average"] if average else []) + [":".join(map(str, p)) for p in prices]
    theirs = parse(subprocess.run(args, capture_output=True, text=True, check=True).stdout); ours = work_out(*read(path), average, prices)
    wrong = [f"{k}: {theirs[k]} is not {ours[k]}"[:600] for k in ours if theirs[k] != ours[k]] + balanced(theirs)
    for w in wrong: print(f"{name}{' average' if average else ''}: {w}")
    return len(wrong), theirs

def made_up(rng, path):
    name = lambda n: b58(hashlib.sha256(f"{n}".encode()).digest())
    tokens = [name(i) for i in range(4)]; wallet = name("w"); have = collections.Counter(); time = 1_700_000_000; out = []; big = rng.random() < 0.2
    amount = lambda: rng.randrange(1, 10 ** rng.choice([1, 3, 6, 16 if big else 9]))
    cash = [SOL, USDC, USDT]; start = {m: 10 ** 17 for m in cash}  # comes in the first transaction
    for n in range(rng.randrange(1, 40)):
        time += rng.randrange(1, 1000); trades = []; before = dict(have)
        if n == 0: have.update(start)
        if rng.random() < 0.15: have[rng.choice(tokens)] += amount()
        for _ in range(rng.choice([0, 1, 1, 1, 2, 3])):
            kind = rng.random(); money = rng.choice([SOL, SOL, USDC, USDT]); t = rng.choice(tokens)
            if kind < 0.45: a, x, b, y = money, amount(), t, amount()
            elif kind < 0.85: a, x, b, y = t, rng.choice([have[t], rng.randrange(1, max(2, have[t] + 1))]), money, amount()
            elif kind < 0.95: a, x, b, y = t, rng.randrange(1, max(2, have[t] + 1)), rng.choice([o for o in tokens if o != t]), amount()
            else: a, x, b, y = SOL, amount(), USDC, amount()
            if a not in MONEY and (not x or have[a] < x): continue
            if trades and rng.random() < 0.3 and trades[-1][2] not in MONEY and trades[-1][2] != b: a, x = trades[-1][2], trades[-1][3]  # a route
            if a == b: continue
            trades.append((a, x, b, y)); have[a] -= x; have[b] += y
        if rng.random() < 0.15:
            t = rng.choice(tokens)
            if have[t]: have[t] -= rng.randrange(1, have[t] + 1)
        if rng.random() < 0.5: have[rng.choice([SOL, SOL, USDC, USDT])] += rng.choice([1, -1, -1]) * amount()  # a tip, a deposit or a transfer
        fee = rng.randrange(9999); have[SOL] -= fee
        if any(v >= 2 ** 63 for v in have.values()): break
        s = b58(hashlib.sha512(f"{n}".encode()).digest()); out.append(f"transaction\t{s}\t{300_000_001 + n}\t{time}\t-\tread\t{before.get(SOL, 0)}\t{have[SOL]}\t{fee}")
        out += [f"trade\tJupiter\t-\t{a}\t{x}\t{b}\t{y}" for a, x, b, y in trades]
        out += [f"change\t{name('a' + t)}\t{t}\t{before.get(t, 0)}\t{have[t]}" for t in tokens + [USDC, USDT] if have[t] != before.get(t, 0)]
    count = sum(l.startswith("transaction") for l in out); order = ",".join(str(i) for i in reversed(range(count))) or "-"
    open(path, "w").write("\n".join(["blood-solana wallet history 1", f"wallet\t{wallet}\t1", f"list\t{wallet}\t1\t-\t{order}\t-"] + out + ["end"]) + "\n")
    return [(m, rng.randrange(1_699_999_000, time), rng.randrange(10 ** 5, 10 ** 7), rng.randrange(1, 10 ** 8)) for m in (USDC, USDC, USDT) if rng.random() < 0.5]

def b58(b):
    n = int.from_bytes(b, "big"); s = ""
    while n: n, r = divmod(n, 58); s = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s

def ask(method, params, last=[0.0]):
    url = os.environ.get("SOLANA_RPC_URL") or "https://api.mainnet-beta.solana.com"
    for wait in range(10):
        clock.sleep(max(0, last[0] + 1.1 - clock.time())); last[0] = clock.time()
        try:
            body = json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)).encode()
            with urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json", "User-Agent": "rpc-client"}), timeout=60) as f: reply = json.load(f)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500: raise SystemExit(f"{method}: the server answered {e.code}")  # the address can hold a key
            clock.sleep(float(e.headers.get("Retry-After") or 0) + 2 * wait); continue
        except (urllib.error.URLError, TimeoutError, ConnectionError): clock.sleep(1 + 2 * wait); continue
        if "error" in reply: raise SystemExit(f"{method}: {reply['error']}")
        return reply["result"]
    raise SystemExit("the server keeps refusing")

def on_chain(path, money):
    """Compares what the program says a wallet's money came to with what the wallet has now."""
    lines = [l.split("\t") for l in open(path).read().splitlines()]; wallet = lines[1][1]; known = {l[1]: l[5] for l in lines if l[0] == "transaction"}
    accounts = [a for p in ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
        for a in ask("getTokenAccountsByOwner", [wallet, {"programId": p}, {"encoding": "jsonParsed", "commitment": "finalized"}])["value"]]
    own = ask("getBalance", [wallet, {"commitment": "finalized"}])["value"]; deposits = wrapped = 0; now = {m: 0 for m in (SOL, USDC, USDT)}; now[SOL] = own
    for a in accounts:
        i = a["account"]["data"]["parsed"]["info"]; now[SOL] += a["account"]["lamports"]; units = int(i["tokenAmount"]["amount"])
        if i["mint"] == SOL: wrapped += units; deposits += a["account"]["lamports"] - units
        else: deposits += a["account"]["lamports"]
        if i["mint"] in (USDC, USDT): now[i["mint"]] += units
    new = [x["signature"] for k in [wallet] + [a["pubkey"] for a in accounts] for x in ask("getSignaturesForAddress", [k, {"limit": 25, "commitment": "finalized"}]) if x["signature"] not in known]
    if new: print(f"{path}: the wallet did something since, such as {new[0]}. Run examples.history again first"); return 1
    failed = bad = 0; saved = {l[1]: int(l[6]) for l in lines if l[0] == "transaction" and l[5] == "failed" and len(l) > 6}
    for s, kind in known.items():
        if kind == "failed":
            t = ask("getTransaction", [s, {"encoding": "json", "maxSupportedTransactionVersion": 1, "commitment": "finalized"}])
            fee = t["meta"]["fee"] if t["transaction"]["message"]["accountKeys"][0] == wallet else 0; failed += fee
            if saved.get(s, fee) != fee: bad += 1; print(f"  {s}: the file says that it cost {saved[s]}, and it was {fee}")
    print(f"{path}: {len(saved)} of {sum(k == 'failed' for k in known.values())} failed transactions have their fee in the file, {sum(saved.values())} lamports. All of them cost {failed}")
    print(f"{path}: {len(known)} transactions. SOL now: {own} of its own, {wrapped} wrapped, {deposits} as deposits in {len(accounts)} token accounts")
    for m, name in ((SOL, "SOL"), (USDC, "USDC"), (USDT, "USDT")):
        paid, got, came, left, came_too, left_too, fees, change = money.get(m, (0,) * 8); short = failed if m == SOL else 0; fits = change - short == now[m]; bad += not fits
        print(f"  {name}: trades {got} - {paid}, beside them {came} - {left} ({came_too} - {left_too} with a trade), network fees {fees} and {short} for failed ones = {change - short}. It has {now[m]}: {'the same' if fits else f'OFF BY {now[m] - change + short}'}")
    return bad

if __name__ == "__main__":
    program = sys.argv[1]; bad = 0
    if sys.argv[2] == "--random":
        seen = collections.Counter(); path = os.path.join(tempfile.mkdtemp(), "h.txt")
        for seed in range(int(sys.argv[3])):
            prices = made_up(random.Random(seed), path)
            n, r = compare(program, path, seed % 2 == 1, prices, f"seed {seed}"); bad += n
            for f in itertools.chain(*r["flags"].values()): seen[f[0]] += 1
            seen["exchange"] += len(r["swaps"]); seen["round trip"] += len(r["rounds"]); seen["result"] += len(r["rows"]); seen["money beside trades"] += len(r["beside"])
            if bad > 5: break
        print("compared:", dict(seen))
    else:
        chain = sys.argv[2] == "--chain"
        for path in sys.argv[2 + chain:]:
            for average in (False, True):
                n, r = compare(program, path, average, (), path); bad += n
            print(f"{path}: {len(r['held'])} tokens, {len(r['rows'])} results")
            if chain: bad += on_chain(path, r["money"])
    print("nothing is wrong" if not bad else f"{bad} differences"); sys.exit(1 if bad else 0)
