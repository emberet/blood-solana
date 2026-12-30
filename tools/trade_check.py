"""Checks the trades this library reads against what the accounts really gained and lost.

    blood build examples.trades.main -o /tmp/trades
    python3 tools/trade_check.py /tmp/trades testdata/trades/*.jsonl

For each saved transaction it replays every movement of tokens and SOL, and first proves the replay:
it must end at the balances the chain recorded. Then each trade must match a venue's instruction in
which one of the trader's accounts lost one amount and an account gained the other, to the last unit. It does not read any
venue's own record of the trade or know where a venue keeps its accounts, so it cannot repeat a
mistake in those. Needs `pip install solders`.
"""
import base64, collections, json, subprocess, sys
from solders.transaction import VersionedTransaction

TOKEN, TOKEN_2022 = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SYSTEM, SOL = "11111111111111111111111111111111", "So11111111111111111111111111111111111111112"
VENUES = {
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun", "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM v4", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool", "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n": "Meteora DLMM Pro", "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora DAMM v1", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC",
}
LETTERS = {c: i for i, c in enumerate("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")}
Move = collections.namedtuple("Move", "step mint source dest authority amount kept")

def unbase58(text):
    n = 0
    for c in text: n = n * 58 + LETTERS[c]
    return b"\0" * (len(text) - len(text.lstrip("1"))) + (n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b"")

num = lambda d, at: int.from_bytes(d[at:at + 8], "little")

def unpack(step):
    """A token program can run several of its instructions as one. This gives the step and its parts."""
    depth, program, accounts, data = step; yield step
    if program not in (TOKEN, TOKEN_2022) or data[:1] != b"\xff": return
    data = data[1:]
    while data:
        n, size = data[0], data[1]
        yield depth + 1, program, accounts[:n], data[2:2 + size]
        accounts, data = accounts[n:], data[2 + size:]

class Replay:
    def __init__(self, result):
        meta = result["meta"]; tx = VersionedTransaction.from_bytes(base64.b64decode(result["transaction"][0])); msg = tx.message
        loaded = meta.get("loadedAddresses") or {"writable": [], "readonly": []}
        self.signature, self.failed = str(tx.signatures[0]), meta["err"] is not None
        keys = self.keys = [str(k) for k in msg.account_keys] + loaded["writable"] + loaded["readonly"]
        inner = collections.defaultdict(list)
        for g in meta["innerInstructions"] or []: inner[g["index"]] += g["instructions"]
        self.steps = []  # depth, program, accounts, data
        for n, i in enumerate(msg.instructions):
            self.steps.append((1, keys[i.program_id_index], [keys[a] for a in i.accounts], bytes(i.data)))
            self.steps += [(x["stackHeight"], keys[x["programIdIndex"]], [keys[a] for a in x["accounts"]], unbase58(x["data"])) for x in inner[n]]
        self.steps = [part for step in self.steps for part in unpack(step)]
        self.before, self.after, self.mint, self.owner = {}, {}, {}, {}
        for side, name in ((self.before, "preTokenBalances"), (self.after, "postTokenBalances")):
            for b in meta[name] or []:
                k = keys[b["accountIndex"]]; side[k] = int(b["uiTokenAmount"]["amount"]); self.mint[k] = b["mint"]; self.owner[k] = b.get("owner")
        self.lamports_before, self.lamports_after = dict(zip(keys, meta["preBalances"])), dict(zip(keys, meta["postBalances"]))
        self.fee = meta["fee"]
        self.moves, self.problems, self.missed = [], [], []
        self.unwrapped = []  # step, who got it and how much, for wrapped SOL that left as plain SOL
        self.replay()

    def replay(self):
        held, lamports = collections.Counter(self.before), collections.Counter(self.lamports_before)
        lamports[self.keys[0]] -= self.fee
        came = collections.defaultdict(list)
        # lamports that a wrapped SOL account keeps and does not count as tokens
        deposit = {k: self.lamports_before[k] - n for k, n in self.before.items() if self.mint[k] == SOL}
        # first which token each account holds, because some instructions do not say
        for depth, p, a, d in self.steps:
            if p in (TOKEN, TOKEN_2022) and d and d[0] in (1, 16, 18): self.mint[a[0]] = a[1]; self.owner[a[0]] = a[2] if d[0] == 1 else str(__import__("solders.pubkey", fromlist=["Pubkey"]).Pubkey.from_bytes(d[1:33]))
        for at, (depth, p, a, d) in enumerate(self.steps):
            if p in (TOKEN, TOKEN_2022) and d:
                k = d[0]; m = None
                if k in (1, 16, 18): deposit[a[0]] = lamports[a[0]]
                if k == 3: m = [a[0], a[1], a[2], num(d, 1), self.mint.get(a[0]) or self.mint.get(a[1])]
                elif k == 12: m = [a[0], a[2], a[3], num(d, 1), a[1]]
                elif k == 26 and d[1] == 1: m = [a[0], a[2], a[3], num(d, 2), a[1]]
                elif k in (7, 14): m = [None, a[1], None, num(d, 1), a[0]]
                elif k in (8, 15): m = [a[0], None, None, num(d, 1), a[1]]
                elif k == 9:  # close: everything left goes to the second account
                    lamports[a[1]] += lamports[a[0]]; lamports[a[0]] = 0
                    if self.mint.get(a[0]) == SOL: held[a[0]] = 0
                elif k == 45:  # wrapped SOL straight to plain SOL
                    n = num(d, 2) if d[1] else held[a[0]]; held[a[0]] -= n; lamports[a[0]] -= n; lamports[a[1]] += n
                    self.moves.append(Move(at, SOL, a[0], None, a[2], n, None)); self.unwrapped.append((at, a[1], n))
                elif k == 17:  # wrapped SOL counts its own lamports again
                    now = lamports[a[0]] - deposit.get(a[0], self.lamports_before[a[0]])
                    if now > held[a[0]]: self.moves.append(Move(at, SOL, None, a[0], None, now - held[a[0]], None))
                    held[a[0]] = now
                if m:
                    source, dest, who, amount, mint = m
                    self.moves.append(Move(at, mint, source, dest, who, amount, None))
                    if source: held[source] -= amount
                    if dest:
                        came[dest].append(len(self.moves) - 1)
                        held[dest] += amount
                    if mint == SOL and source and dest: lamports[source] -= amount; lamports[dest] += amount
            elif p == SYSTEM and len(d) >= 12:
                k = int.from_bytes(d[:4], "little")
                if k == 2: s, t, n = a[0], a[1], num(d, 4)
                elif k == 0: s, t, n = a[0], a[1], num(d, 4)
                elif k == 3: seed = num(d, 36); s, t, n = a[0], a[1], num(d, 44 + seed)
                elif k == 11: s, t, n = a[0], a[2], num(d, 4)
                else: continue
                lamports[s] -= n; lamports[t] += n
                if k == 2: self.moves.append(Move(at, "lamports", s, t, s, n, None))
        # opening an account takes a deposit, which is not part of a trade: the first of two or more
        # payments to an account that had nothing, by the same payer in the same instruction
        paid = collections.defaultdict(list)
        for n, m in enumerate(self.moves):
            if m.mint == "lamports" and not self.lamports_before.get(m.dest): paid[m.source, m.dest, self.parent(m.step)].append(n)
        self.deposits = {group[0] for group in paid.values() if len(group) > 1}
        # what each account ends with. A token that keeps part of a transfer shows as a shortfall.
        self.proved = set()
        for k in set(self.before) | set(self.after) | set(came):
            if self.mint.get(k) == SOL: continue
            end = self.after.get(k, 0)
            if held[k] == end: self.proved.add(k)
            elif len(came[k]) == 1 and held[k] > end: self.moves[came[k][0]] = self.moves[came[k][0]]._replace(kept=held[k] - end); self.proved.add(k)
            else: self.problems.append(f"{k}: replay ends at {held[k]}, the chain at {end}")
        # lamports that a program moved by itself, without an instruction that says so
        self.direct = {k: self.lamports_after[k] - lamports[k] for k in self.keys}

    def parent(self, at):
        depth = self.steps[at][0]
        while at > 0 and self.steps[at][0] >= depth: at -= 1
        return at

    def under(self, at):
        end = at + 1
        while end < len(self.steps) and self.steps[end][0] > self.steps[at][0]: end += 1
        return end

    def flows(self, at, trader):
        """For each token: which of the trader's accounts paid, what every account paid (`out`) and got
        (`gross`), and what it gained or lost in all (`net`)."""
        end = self.under(at); gross, net, out = (collections.defaultdict(collections.Counter) for _ in range(3)); mine = collections.defaultdict(set)
        for n, m in enumerate(self.moves):
            if not at < m.step < end or n in self.deposits: continue
            if m.source: out[m.mint][m.source] += m.amount; net[m.mint][m.source] -= m.amount
            if m.source and m.authority == trader: mine[m.mint].add(m.source)
            if m.dest: gross[m.mint][m.dest] += m.amount - (m.kept or 0); net[m.mint][m.dest] += m.amount - (m.kept or 0)
        return mine, out, gross, net

def check(r, trades):
    """One line for each thing that is wrong, and how many trades each rule proved."""
    wrong, how, used, missed = list(r.problems), collections.Counter(), set(), r.missed
    direct_sales = collections.Counter()
    for t in trades:
        trader, a, x, b, y = t["trader"], t["in"], t["amount_in"], t["out"], t["amount_out"]; matched = None; to = []
        for at, (depth, p, _, _) in enumerate(r.steps):
            if VENUES.get(p) != t["venue"] or at in used: continue
            mine, out, gross, net = r.flows(at, trader)
            token_in = "lamports" if a == SOL and not mine[SOL] else a
            # a route back to where it started pays and gets with one account, so its two sides are
            # all that left and all that came
            paid = [-net[token_in][k] if a != b else out[a][k] for k in mine[token_in]]
            if x not in paid: continue
            # a route's own account can turn the output into plain SOL for whoever gets it
            if b == SOL and any(at < s < r.under(at) and n == y and dest not in r.mint for s, dest, n in r.unwrapped): matched = at, "paid out as plain SOL by the token program"; break
            if b == SOL and not any(n > 0 for n in net[SOL].values()): matched = at, "sale for plain SOL"; direct_sales[trader] += y; break
            to = [k for k, n in (net if a != b else gross)[b].items() if n == y]
            if to: matched = at, "both sides"; how["paid out to the trader" if any(r.owner.get(k) == trader for k in to) else "paid out to another account"] += 1; break
        if not matched: wrong.append(f"no {t['venue']} instruction moved {x} of {a} for {y} of {b}"); continue
        at = matched[0]; used.add(at); how[matched[1]] += 1
        # what each token kept for itself, of what left the trader's account and of what came in the end
        inside = [m for m in r.moves if at < m.step < r.under(at) and m.kept]
        sent = {k for k in mine[token_in] if x == (-net[token_in][k] if a != b else out[a][k])}
        kept = [(a, sum(m.kept for m in inside if m.mint == a and m.source in sent)), (b, sum(m.kept for m in inside if m.mint == b and m.dest in to))]
        listed = [(f[1], int(f[2])) for f in (f.split(":") for f in t["fees"].split(",")) if f[0] == "token"]
        if listed != [k for k in kept if k[1]]: wrong.append(f"the tokens kept {kept}, and the trade lists {listed}")
        if listed: how["with a tax that the token kept"] += 1
        if t["pool"] != "-" and not any(t["pool"] in accounts for _, _, accounts, _ in r.steps[at:r.under(at)]): wrong.append(f"{t['pool']} has no part in the trade it is given as the pool of")
    # a curve pays plain SOL straight into the wallet, so what is left over there must be the sales
    for trader, total in direct_sales.items():
        if r.direct.get(trader) != total: wrong.append(f"{trader} got {r.direct.get(trader)} lamports, not {total}")
    # nothing may be missed: a venue's instruction where one signer's token left and another arrived
    skip = 0
    for at, (depth, p, accounts, data) in enumerate(r.steps):
        if at < skip or p not in VENUES: continue
        if at in used:
            if VENUES[p] == "Jupiter" or data[:8] == bytes([43, 100, 73, 19, 233, 246, 111, 148]): skip = r.under(at)
            continue
        if r.under(at) == at + 1: continue
        for who in {m.authority for m in r.moves if at < m.step < r.under(at) and m.authority}:
            mine, out, gross, net = r.flows(at, who)
            gave = {t for t in net for k, n in net[t].items() if n < 0 and k in mine[t]}; took = {t for t in net for k, n in net[t].items() if n > 0 and r.owner.get(k) == who}
            took -= {m.mint for m in r.moves if at < m.step < r.under(at) and not m.source and m.mint != SOL}  # new shares of a pool, for tokens put in it
            if gave and took - gave: how["not read: " + VENUES[p] + " " + data[:8].hex()] += 1; missed.append((at, VENUES[p], data[:8].hex())); break
    return wrong, how

def read_trades(program, files):
    out = collections.defaultdict(list)
    for part in range(0, len(files), 400):
        text = subprocess.run([program, "--saved"] + files[part:part + 400], capture_output=True, text=True, check=True).stdout
        for l in text.splitlines():
            s, slot, venue, pool, trader, a, x, b, y, fees = l.split("\t")
            out[s].append(dict(venue=venue, pool=pool, trader=trader, **{"in": a, "out": b}, amount_in=int(x), amount_out=int(y), fees=fees))
    return out

if __name__ == "__main__":
    program, files = sys.argv[1], sys.argv[2:]; total, seen, bad, done = collections.Counter(), collections.Counter(), 0, set()
    single = [f for f in files if not f.endswith(".jsonl")]
    # one file of many replies at a time, because two of them can have the same transaction
    for group in [[f] for f in files if f.endswith(".jsonl")] + ([single] if single else []):
        trades = read_trades(program, group)
        for result in [json.loads(line)["result"] for f in group for line in open(f) if line.strip()]:
            r = Replay(result)
            if r.signature in done: continue
            done.add(r.signature)
            if r.failed:
                if trades[r.signature]: bad += 1; print(f"{r.signature}: trades in a transaction that failed")
                continue
            wrong, how = check(r, trades[r.signature]); total += how
            for t in trades[r.signature]: seen[t["venue"]] += 1
            for w in wrong: bad += 1; print(f"{r.signature}: {w}")
    print(f"{sum(seen.values())} trades in {len(done)} transactions:", ", ".join(f"{v} {n}" for v, n in seen.most_common()))
    for k, n in sorted(total.items()): print(f"  {n:5} {k}")
    print("nothing is wrong" if not bad else f"{bad} problems"); sys.exit(1 if bad else 0)
