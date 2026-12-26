"""Runs every side of the benchmark in turn and compares them. See README.md in this folder.

    python3 bench/run.py CORPUS --blood BIN --rust BIN [--js] [--turns 12] [--only OP,OP] [--json FILE]

A win needs more than a better middle value. Each turn runs every program once, in an order that
changes, and gives one ratio per operation. Blood wins only if the 95% range of the middle ratio,
from 4,000 resamples of the turns, is entirely above 1.
"""
import argparse, collections, fcntl, json, os, random, statistics as st, subprocess, sys

p = argparse.ArgumentParser(); p.add_argument("corpus"); p.add_argument("--blood", required=True); p.add_argument("--rust")
p.add_argument("--js", action="store_true"); p.add_argument("--turns", type=int, default=12); p.add_argument("--rounds", type=int, default=3)
p.add_argument("--only", default=""); p.add_argument("--json"); a = p.parse_args()
here = os.path.dirname(os.path.abspath(__file__)); only = set(filter(None, a.only.split(",")))
progs = {"blood": [a.blood, a.corpus]}
if a.rust: progs["rust"] = [a.rust, a.corpus]
if a.js: progs["js"] = ["node", os.path.join(here, "js", "rivals.js"), a.corpus]

# one measurement at a time on this machine, so two runs cannot slow each other down
lock = open("/tmp/blood-solana-bench.lock", "w"); fcntl.flock(lock, fcntl.LOCK_EX)

def run(cmd, mode): return [l.split() for l in subprocess.run(cmd + [mode], capture_output=True, text=True, check=True).stdout.splitlines()]

def run_only(op): return [l.split() for l in subprocess.run(progs["blood"] + [str(a.rounds), op], capture_output=True, text=True, check=True).stdout.splitlines()]

# every side must give the same bytes for the same input
want, bad = {}, []
for name in progs:
    for op, lib, h in run(progs[name], "hash"): want.setdefault(op, {})[lib] = h
for op, libs in want.items():
    if len(set(libs.values())) != 1: bad.append(f"{op}: {libs}")
print("outputs:", "the same everywhere" if not bad else "DIFFERENT\n  " + "\n  ".join(bad))

random.seed(1); data = collections.defaultdict(dict)  # (op, lib) -> turn -> ns
for turn in range(a.turns):
    order = list(progs); random.shuffle(order)
    if turn % 2: order.reverse()
    for name in order:
        if name == "js" and turn >= 3: continue  # far slower, so three turns are enough
        got = collections.defaultdict(list)
        for op, lib, ns in run(progs[name], str(a.rounds)) if name != "blood" or not only else [x for o in sorted(only) for x in run_only(o)]:
            if not only or op in only: got[op, lib].append(float(ns))
        for k, v in got.items(): data[k][turn] = st.median(v)

rows = []; ops = list(dict.fromkeys(op for op, _ in data))
for op in ops:
    ours = data.get((op, "blood"))
    for (o, lib), theirs in data.items():
        if o != op or lib == "blood" or not ours: continue
        turns = sorted(set(ours) & set(theirs)); r = [theirs[t] / ours[t] for t in turns]
        boot = sorted(st.median(random.choices(r, k=len(r))) for _ in range(4000)); lo, hi = boot[100], boot[3899]
        rows.append(dict(op=op, rival=lib, blood_ns=round(st.median(ours.values()), 2), rival_ns=round(st.median(theirs.values()), 2),
                         ratio=round(st.median(r), 3), low=round(lo, 3), high=round(hi, 3), verdict="win" if lo > 1 else "loss" if hi < 1 else "tie"))
rows.sort(key=lambda x: (ops.index(x["op"]), x["rival_ns"]))
print(f"{'operation':10} {'rival':24} {'blood ns':>10} {'rival ns':>10} {'speedup':>8}  95% range")
for x in rows: print(f"{x['op']:10} {x['rival']:24} {x['blood_ns']:10.1f} {x['rival_ns']:10.1f} {x['ratio']:7.2f}x  {x['low']:.2f}-{x['high']:.2f} {x['verdict'].upper()}")
beaten = [op for op in ops if (v := [x["verdict"] for x in rows if x["op"] == op]) and all(y == "win" for y in v)]
print(f"beats every rival on {len(beaten)} of {len(ops)} operations; not yet: {', '.join(o for o in ops if o not in beaten) or 'none'}")
if a.json: json.dump(dict(outputs_match=not bad, rows=rows), open(a.json, "w"), indent=1)
sys.exit(1 if bad else 0)
