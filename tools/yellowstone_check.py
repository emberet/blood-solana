"""Runs the Yellowstone example against a pretend server that uses the project's own messages.

    cargo build --release --manifest-path tools/yellowstone/Cargo.toml
    blood build examples.yellowstone.main -o /tmp/yellowstone
    blood build examples.trades.main -o /tmp/trades
    python3 tools/yellowstone_check.py /tmp/yellowstone /tmp/trades testdata/trades/*.jsonl

The server sends the saved mainnet transactions, a slot at a time, and drops the caller again and again:
with an error, without a word, and by going silent. The example must print each trade once and in order,
exactly as the library reads them from the saved replies. The same with one that fails every second try to
come back. Then with a server that forgets quickly, and with one that is too old to know how to start
from a slot: there it must tell the gap. Needs `pip install solders`.
"""
import base64, collections, concurrent.futures, json, os, random, socket, subprocess, sys, tempfile, time
from solders.transaction import VersionedTransaction
from trade_check import unbase58

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yellowstone/target/release/yellowstone-fake")

def prepared(reply, slot):
    r = reply["result"]; m = r["meta"]; t = VersionedTransaction.from_bytes(base64.b64decode(r["transaction"][0])); g = t.message; kind = type(g).__name__
    h, loaded = g.header, m.get("loadedAddresses") or {"writable": [], "readonly": []}
    balances = lambda name: [[b["accountIndex"], b["mint"], b.get("owner"), b["uiTokenAmount"]["amount"], b["uiTokenAmount"]["decimals"]] for b in m[name] or []]
    c = g.config if kind == "MessageV1" else None
    return {
        "slot": slot, "signatures": [bytes(s).hex() for s in t.signatures], "all_keys": [str(k) for k in g.account_keys] + loaded["writable"] + loaded["readonly"],
        "message": {
            "header": [h.num_required_signatures, h.num_readonly_signed_accounts, h.num_readonly_unsigned_accounts], "keys": [bytes(k).hex() for k in g.account_keys],
            "blockhash": bytes(g.recent_blockhash).hex(), "instructions": [[i.program_id_index, bytes(i.accounts).hex(), bytes(i.data).hex()] for i in g.instructions], "versioned": kind != "Message",
            "lookups": [[bytes(l.account_key).hex(), bytes(l.writable_indexes).hex(), bytes(l.readonly_indexes).hex()] for l in g.address_table_lookups] if kind == "MessageV0" else [],
            "config": [c.priority_fee, c.compute_unit_limit, c.loaded_accounts_data_size_limit, c.heap_size] if c else None},
        "meta": {
            "failed": m["err"] is not None, "fee": m["fee"], "pre": m["preBalances"], "post": m["postBalances"], "logs": m["logMessages"] or [],
            "inner": [[x["index"], [[i["programIdIndex"], bytes(i["accounts"]).hex(), unbase58(i["data"]).hex(), i.get("stackHeight")] for i in x["instructions"]]] for x in m["innerInstructions"] or []],
            "tokens_before": balances("preTokenBalances"), "tokens_after": balances("postTokenBalances"),
            "writable": [unbase58(k).hex() for k in loaded["writable"]], "readonly": [unbase58(k).hex() for k in loaded["readonly"]]}}

def run(client, transactions, seconds, window, drops, honest, slot_ms=20, more=()):
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    log = tempfile.TemporaryFile("w+"); server = subprocess.Popen([SERVER, str(port), transactions, "a-test-token", str(window), str(drops), str(slot_ms), honest], stdout=log)
    try:
        for _ in range(100):  # until it listens
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0: break
            time.sleep(0.1)
        run = lambda token, secs, *more: subprocess.run([client, str(int(secs)), f"http://127.0.0.1:{port}", *more], capture_output=True, text=True, env=os.environ | {"YELLOWSTONE_TOKEN": token})
        wrong = run("wrong", 2); assert wrong.returncode == 1 and "no such token" in wrong.stderr, wrong.stderr
        assert "wrong" not in wrong.stderr and "127.0.0.1" not in wrong.stderr
        p = run("a-test-token", seconds, *more)
    finally: server.terminate(); server.wait()
    log.seek(0); return p, log.read()

if __name__ == "__main__":
    client, trades, files = sys.argv[1], sys.argv[2], sys.argv[3:]; rng = random.Random(4); seen = set(); order = []
    for line in (l for f in files for l in open(f)):
        reply = json.loads(line); key = reply["result"]["transaction"][0]
        if key not in seen: seen.add(key); order.append(reply)
    rng.shuffle(order); slot = 1_003; count = collections.Counter(); folder = tempfile.mkdtemp(); path = os.path.join(folder, "transactions"); replies = os.path.join(folder, "replies")
    with open(path, "w") as f, open(replies, "w") as g:
        for n in range(len(order)):
            if rng.random() < 0.6: slot += rng.randrange(1, 3)
            if slot % 11 == 0: slot += 1
            order[n]["result"]["slot"] = slot
        # in one slot, the server sends every second one after the word that the slot is done
        by = collections.defaultdict(list)
        for r in order: by[r["result"]["slot"]].append(r)
        for s in sorted(by):
            for r in by[s]: f.write(json.dumps(prepared(r, s)) + "\n"); count[type(VersionedTransaction.from_bytes(base64.b64decode(r["result"]["transaction"][0])).message).__name__] += 1
            for r in by[s][::2] + by[s][1::2]: g.write(json.dumps(r) + "\n")
    programs = ("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P", "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA")
    want, now = [], None
    for line, r in zip(open(replies), (json.loads(l) for l in open(replies))):
        keys = prepared(r, 0)["all_keys"]
        if r["result"]["meta"]["err"] or not set(programs) & set(keys): continue
        one = os.path.join(folder, "one"); open(one, "w").write(line)
        want += subprocess.run([trades, "--saved", one], capture_output=True, text=True, check=True).stdout.splitlines()
    print(f"{len(order)} transactions in {len(by)} slots, {dict(count)}; {len(want)} trades to expect"); bad = 0
    seconds = (max(by) - 1_000) * 0.022 + 20
    # each run has a server of its own and mostly waits, so all of them go at the same time
    pool = concurrent.futures.ThreadPoolExecutor(); start = lambda *a, **k: pool.submit(run, client, path, *a, **k)
    calm, shaky = start(seconds + 32, 100_000, 6, "honest"), start(seconds + 32, 100_000, 6, "honest-shaky")
    limited = [(name, start(seconds, window, 4, honest)) for name, window, honest in (("a server that keeps 5 slots", 5, "honest"), ("a server that cannot start from a slot", 100_000, "old"))]
    loud = start(9, 100_000, 3, "honest-loud", more=[f"account:{programs[0]}"])
    p, log = calm.result(); got = p.stdout.splitlines()
    ends = collections.Counter(l.split(" in way ")[1] for l in log.splitlines() if " in way " in l)
    print(f"6 drops {dict(ends)}: {len(got)} trades, {'the same ones in the same order' if got == want else 'NOT the same'}; notes: {dict(collections.Counter(l.split(',')[0] for l in p.stderr.splitlines()))}; {log.count('pings from') and log.splitlines()[-1]}")
    bad += got != want or "missing" in p.stderr or sum(ends.values()) != 6
    if got != want: print("  missing", [w for w in want if w not in got][:2], "extra", [g for g in got if g not in want][:2], "repeated", len(got) - len(set(got)))
    p, log = shaky.result(); got = p.stdout.splitlines(); refused = log.count("refused call")
    fine = got == want and "missing" not in p.stderr and refused == 3 and log.count(" in way ") == 3 and log.count("asked for the oldest") == 3
    print(f"a server that fails when it is asked to go on: 3 drops, {refused} failures, {len(got)} trades, {'the same ones in the same order' if fine else 'WRONG'}"); bad += not fine
    for name, one in limited:
        p, log = one.result(); got = p.stdout.splitlines(); gaps = [l for l in p.stderr.splitlines() if "missing" in l]
        spans = [(int(l.split("from slot ")[1].split(" ")[0]), int(l.split("to slot ")[1])) for l in gaps]
        lost = [w for w in want if w not in got]; told = all(any(a <= int(w.split("\t")[1]) <= b for a, b in spans) for w in lost)
        fine = told and got == [w for w in want if w in got] and len(got) == len(set(got)) and gaps
        print(f"{name}: {len(got)} trades and {len(gaps)} gaps, {len(lost)} lost and {'every one is in a gap' if told else 'NOT all in gaps'}, {'in order and none twice' if fine else 'WRONG'}"); bad += not fine
    # an account that changes in every slot, through three drops
    p, log = loud.result(); lines = [l.split("\t") for l in p.stdout.splitlines()]; at = [int(l[1]) for l in lines]
    fine = len(at) > 200 and at == list(range(at[0], at[0] + len(at))) and all(l[0] == "account" and l[2] == programs[0] and int(l[3]) == 2 * int(l[1]) and l[4] == "8" for l in lines) and "missing" not in p.stderr
    print(f"an account: {len(at)} changes in {len(at)} slots, {'each once and in order' if fine else 'WRONG'}; {p.stderr.count('back after')} drops"); bad += not fine
    print("nothing is wrong" if not bad else "something is wrong"); sys.exit(1 if bad else 0)
