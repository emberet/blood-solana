"""Checks the files that `report` writes against sums made in another way.

    blood build report.main -o /tmp/report
    python3 tools/report_check.py /tmp/report FOLDER ...      # folders that it wrote
    python3 tools/report_check.py /tmp/report --random 500    # made-up histories
    python3 tools/report_check.py --sample FOLDER             # the made-up history of report/sample

It reads the saved history itself, works out the profit with tools/profit_check.py, and compares every
number in trades.csv and profit.csv. Everything that the profit leaves out must be in not_included.csv,
with the money that moved beside trades, and its first line must say so if something could not be read.
"""
import collections, csv, datetime, hashlib, os, random, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import profit_check as pc

COLUMNS = {pc.SOL: "sol", pc.USDC: "usdc", pc.USDT: "usdt"}

def units(text, decimals):
    """The whole number behind an amount, by moving the point and not by any arithmetic."""
    if text.endswith(" units"): assert decimals is None; return int(text[:-6])
    sign, text = (-1, text[1:]) if text.startswith("-") else (1, text)
    whole, _, rest = text.partition("."); assert len(rest) == (decimals or 0), (text, decimals)
    return sign * int(whole + rest)

def rows(folder, name):
    with open(os.path.join(folder, name), newline="") as f: found = list(csv.reader(f))
    assert all(len(r) == len(found[0]) for r in found), f"{name}: lines of different lengths"
    for r in found[1:]:
        for c in r: assert not c or c[0] not in "=+@\t\r\n" and (c[0] != "-" or c[1:].replace(".", "").isdigit()), f"{name}: a cell that can run: {c!r}"
    return [dict(zip(found[0], r)) for r in found[1:]]

def check(folder, average):
    path = os.path.join(folder, "progress.txt"); history, fees = pc.read(path); want = pc.work_out(history, fees, average); wrong = []
    decimals = {pc.SOL: 9, pc.USDC: 6, pc.USDT: 6}; lines = [l.split("\t") for l in open(path).read().splitlines()]
    for l in lines:
        if l[0] == "decimals": decimals[l[1]] = int(l[2])
    n = lambda text, mint: units(text, decimals.get(mint))
    when = lambda t: "" if t is None else datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    got = [(r["signature"], r["time_utc"], r["token_in"], n(r["amount_in"], r["token_in"]), r["token_out"], n(r["amount_out"], r["token_out"])) for r in rows(folder, "trades.csv")]
    ours = [(t["sig"], when(t["time"]), *x) for t in history for x in t["trades"]]
    if collections.Counter(got) != collections.Counter(ours): wrong.append("trades.csv has other trades")
    table = rows(folder, "profit.csv"); result = {}
    if len({r["token"] for r in table}) != len(table): wrong.append("a token has several lines")
    for r in table:
        for money, c in COLUMNS.items():
            cells = [r[f"{c}_{k}"] for k in ("paid", "got", "cost_of_sold", "got_for_sold", "profit", "cost_of_held")]
            if any(cells): result[r["token"], money] = tuple(n(x, money) for x in cells)
    theirs = {k: (v[0], v[1], v[3], v[4], v[5], v[7]) for k, v in want["rows"].items()}
    if result != theirs: wrong.append(f"profit.csv: {[(k, result.get(k), theirs.get(k)) for k in result.keys() | theirs.keys() if result.get(k) != theirs.get(k)][:3]}")
    if {r["token"]: n(r["held"], r["token"]) for r in table} != want["held"]: wrong.append("profit.csv: other amounts held")
    if {r["token"]: int(r["things_not_included"]) for r in table if r["things_not_included"] != "0"} != {m: len(f) for m, f in want["flags"].items()}: wrong.append("profit.csv: other counts of things not included")
    # these runs use no network, so what wallets show is not known, and every token but SOL and the stablecoins must say so
    beside = [(r["token"], r["held_shown_now"], r["factor"]) for r in table] + [(r[f"token_{w}"], r[f"amount_{w}_shown_now"], r[f"factor_{w}"]) for r in rows(folder, "trades.csv") for w in ("in", "out")]
    if any((x, f) != ("", "" if m in COLUMNS else "not looked up") for m, x, f in beside): wrong.append("a shown amount that nobody looked up")
    out = rows(folder, "not_included.csv"); kinds = collections.Counter(r["what"] for r in out)
    names = {"arrived": "arrived", "left": "left", "bought-with-token": "bought with a token", "sold-for-token": "sold for a token", "sold-without-cost": "sold without a cost", "sold-for-other-money": "sold for other money", "not-in-history": "not in the history"}
    listed = collections.Counter((r["what"], r["token"], n(r["amount"], r["token"]), r["signature"]) for r in out if r["token"] and r["what"] != "network fees")
    moved = collections.Counter((r["what"][6:], r["token"], n(r["amount"], r["token"]), r["signature"], "with a trade" in r["explanation"]) for r in out if r["what"] in ("money came", "money left"))
    if moved != collections.Counter((way, m, x, s, traded) for m, x, way, traded, s in want["beside"]): wrong.append("not_included.csv: other money beside trades")
    sums = {(r["what"][15:], r["token"]): n(r["amount"], r["token"]) for r in out if r["what"].startswith("all money that ")}
    if sums != {(way, m): v[k] for m, v in want["money"].items() for way, k in (("came", 2), ("left", 3)) if v[k]}: wrong.append(f"not_included.csv: other sums of money beside trades: {sums}")
    missing = sum(kinds[k] for k in ("transaction not read", "transactions missing", "exchange not read", "order not known"))
    first = out[0]["explanation"] if out[0]["what"] == "READ THIS FIRST" else ""
    if kinds["READ THIS FIRST"] != bool(missing) or bool(missing) != first.startswith(f"{missing} thing"): wrong.append("not_included.csv: the first line does not say what is missing")
    for m, flags in want["flags"].items():
        for f in flags:
            what = names.get(f[0]) or f"{f[2]} in a mixed trade"
            if not listed[what, m, f[1], f[-1]]: wrong.append(f"not_included.csv lacks {what} {m} {f[1]}")
            listed[what, m, f[1], f[-1]] -= 1
    if kinds["money exchanged"] != len(want["swaps"]) or kinds["round trip"] != len(want["rounds"]): wrong.append("not_included.csv: other exchanges")
    if kinds["transaction not read"] != sum(l[0] == "transaction" and l[5] == "unread" for l in lines): wrong.append("not_included.csv: other unread transactions")
    if [n(r["amount"], pc.SOL) for r in out if r["what"] == "network fees"] != [fees]: wrong.append("not_included.csv: other network fees")
    return wrong, len(ours), len(table), kinds

def sample(folder):
    """A made-up wallet that has a bit of everything."""
    name = lambda t: pc.b58(hashlib.sha256(f"sample {t}".encode()).digest()); sig = lambda k: pc.b58(hashlib.sha512(f"sample {k}".encode()).digest())
    me, a, b, c = name("wallet"), name("token a"), name("token b"), name("token c"); out = []; held = collections.Counter(); time = 1_798_000_000
    def tx(trades, others=(), reading="read", fee_paid=5_000):
        nonlocal time
        k = sum(l.startswith("transaction") for l in out); time += 5_000; before = dict(held)
        for v, x, n, y, m, fee in trades: held[x] -= n; held[y] += m
        for m, n in others: held[m] += n
        held[pc.SOL] -= fee_paid
        out.append(f"transaction\t{sig(k)}\t{300_000_000 + k * 12_000}\t{time}\t-\t" + (f"read\t{before.get(pc.SOL, 0)}\t{held[pc.SOL]}\t{fee_paid}" if reading == "read" else reading))
        if reading != "read": return
        for v, x, n, y, m, fee in trades: out.append(f"trade\t{v}\t{name('pool ' + v)}\t{x}\t{n}\t{y}\t{m}" + (f"\tpool\t{pc.SOL}\t{fee}" if fee else ""))
        used = [m for m in (a, b, c, pc.USDC) if held[m] != before.get(m, 0)]
        for m in used: out.append(f"change\t{name('account ' + m)}\t{m}\t{before.get(m, 0)}\t{held[m]}")
        for m in used: out.append(f"decimals\t{m}\t{ {a: 6, b: 9, c: 0, pc.USDC: 6}[m] }")
    tx([], [(pc.SOL, 5_000_000_000)], fee_paid=0)  # somebody sent it, and paid for that
    # an app takes 1% beside the first three trades
    tx([("PumpSwap", pc.SOL, 1_000_000_000, a, 2_500_000_000, 2_500_000)], [(pc.SOL, -10_000_000)])
    tx([("PumpSwap", pc.SOL, 500_000_000, a, 1_000_000_000, 1_250_000)], [(pc.SOL, -5_000_000)])
    tx([("Jupiter", a, 3_000_000_000, pc.SOL, 1_800_000_000, 0)], [(pc.SOL, -18_000_000)])
    tx([], [(b, 7_000_000_000)])
    tx([("Orca Whirlpool", b, 4_000_000_000, pc.USDC, 12_340_000, 0)])
    tx([], reading="failed")
    tx([("Raydium CPMM", pc.USDC, 10_000_000, c, 42, 0)])
    tx([("Raydium CPMM", c, 40, pc.USDC, 8_500_000, 0)])
    tx([], [(pc.USDC, -5_000_000)])
    tx([], reading='unread\t=HYPERLINK("http://example.com","the server\'s own words, which must not run")')
    tx([("Meteora DLMM", a, 200_000_000, b, 1_000_000_000, 0)])
    count = sum(l.startswith("transaction") for l in out)
    os.makedirs(folder, exist_ok=True)
    text = ["blood-solana wallet history 1", f"wallet\t{me}\t1", f"list\t{me}\t1\t-\t{','.join(map(str, reversed(range(count))))}\t-"] + out + ["end"]
    open(os.path.join(folder, "progress.txt"), "w").write("\n".join(text) + "\n")
    print(me)

if __name__ == "__main__":
    if sys.argv[1] == "--sample": sample(sys.argv[2]); sys.exit()
    program = sys.argv[1]; bad = 0; seen = collections.Counter(); folders = sys.argv[2:]
    if folders[0] == "--random":
        top = tempfile.mkdtemp(); folders = []
        for seed in range(int(sys.argv[3])):
            f = os.path.join(top, str(seed)); os.mkdir(f); pc.made_up(random.Random(seed), os.path.join(f, "progress.txt")); folders.append(f)
    for f in folders:
        wallet = open(os.path.join(f, "progress.txt")).read().splitlines()[1].split("\t")[1]
        # the way of the first run is not known, so write them again in both, and leave first in first out
        for average in (True, False):
            subprocess.run([program, wallet, f, "--offline"] + ["--average"] * average, check=True, capture_output=True)
            wrong, trades, tokens, kinds = check(f, average); bad += len(wrong); seen += kinds; seen["trade"] += trades; seen["token"] += tokens
            for w in wrong[:5]: print(f"{f}{' average' if average else ''}: {w}")
        if bad > 5: break
    print(f"{len(folders)} histories, in both ways of counting: {dict(seen)}"); print("nothing is wrong" if not bad else f"{bad} differences"); sys.exit(1 if bad else 0)
