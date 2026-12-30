"""Runs the Yellowstone example against a pretend server that uses the project's own messages.

    cargo build --release --manifest-path tools/yellowstone/Cargo.toml
    blood build examples.yellowstone.main -o /tmp/yellowstone
    blood build examples.trades.main -o /tmp/trades
    python3 tools/yellowstone_check.py /tmp/yellowstone /tmp/trades testdata/trades/*.jsonl

The server sends the saved mainnet transactions, a slot at a time, and drops the caller again and again:
with an error, without a word, by going silent, and by sending pings but no slots. The example must print
each trade once and in order, exactly as the library reads them from the saved replies. The same with one
that has two short faults after each drop, through a connection that is cut at chosen bytes, and through one
that dies there without a word, which only `silent_ms` can find out. Then with
servers that keep 5, 100 and 150 slots, and with one that is too old to know how to start from a slot:
there it must tell the gap, and still take what the server has. Last, a wallet that is followed by its
token accounts. Needs `pip install solders`. Takes about a minute and a half.
"""
import base64, collections, concurrent.futures, json, os, random, re, socket, struct, subprocess, sys, tempfile, threading, time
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

def messages(data):
    """The kind of each message in a stream, and where its five bytes in front, its first byte and its end are."""
    at = 0
    while at + 5 <= len(data):
        size = int.from_bytes(data[at + 1:at + 5], "big"); end = at + 5 + size
        if end > len(data): return
        i = at + 5
        while i < end and data[i] == 0x0a: i += 2 + data[i + 1]  # the names of the filters, all shorter than 128
        yield {0x12: "account", 0x1a: "slot", 0x22: "transaction", 0x32: "ping"}.get(data[i] if i < end else 0, "other"), at, at + 5, end
        at = end

def http2_frames(data):
    at = 0
    while at + 9 <= len(data):
        size = int.from_bytes(data[at:at + 3], "big")
        if at + 9 + size > len(data): return
        yield data[at + 3], at, at + 9, at + 9 + size
        at += 9 + size

def place(data, cut):
    """Where to cut what a server sent, or None if it has not come that far. `cut` is a part and a count."""
    part, nth = cut; frames = list(http2_frames(data)); body, origin = b"", []
    if part == "settings": return next((end for kind, _, _, end in frames if kind == 4), None)
    if part == "headers": return next((start + 3 for kind, _, start, _ in frames if kind == 1), None)
    if part == "no message": return next((end for kind, _, _, end in frames if kind == 1), None)
    if part == "frame":
        found = [at + 4 for kind, at, _, _ in frames if kind == 0]
        return found[nth] if len(found) > nth else None
    for kind, _, start, end in frames:
        if kind == 0: body += data[start:end]; origin += range(start, end)
    kind, _, where = part.partition(" "); found = [m for m in messages(body) if m[0] == kind]
    if len(found) <= nth: return None
    _, prefix, first, end = found[nth]
    return origin[{"length": prefix + 2, "start": first, "middle": (first + end) // 2, "last byte": end - 1, "end": end - 1}[where]] + (where == "end")

class Cutter:
    """Stands between the caller and the server, and cuts one connection after the other at the given places.
    With `dead` it stays open there and nothing more comes, as when a computer on the way is gone."""
    def __init__(self, server, cuts, dead=False):
        self.server, self.cuts, self.dead, self.done, self.count, self.came, self.went = server, cuts, dead, [], 0, [], []; self.listener = socket.create_server(("127.0.0.1", 0)); self.port = self.listener.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()
    def serve(self):
        while True:
            try: near, _ = self.listener.accept()
            except OSError: return
            self.came.append(time.monotonic())
            # a call with a wrong token is let through first, so the cuts start at the second one
            cut = self.cuts[self.count - 1] if 1 <= self.count <= len(self.cuts) else None; self.count += 1
            far = socket.create_connection(("127.0.0.1", self.server))
            for f in self.up, self.down: threading.Thread(target=f, args=(near, far, cut), daemon=True).start()
    def up(self, near, far, cut):
        try:
            while data := near.recv(65536): far.sendall(data)
            far.shutdown(socket.SHUT_WR)
        except OSError: pass
    def down(self, near, far, cut):
        seen, sent = b"", 0
        try:
            while data := far.recv(65536):
                if not cut: near.sendall(data); continue
                seen += data; at = place(seen, cut)
                near.sendall(seen[sent:at]); sent = len(seen)
                if at is None: continue
                self.done.append(cut); self.went.append(time.monotonic())
                if self.dead: return
                # every second one ends with a reset and not in the ordinary way. macOS can lose a reset that
                # comes right after data, and then the caller's socket stays open with nobody at the other end.
                if len(self.done) % 2: time.sleep(0.05); near.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                break
        except OSError: pass
        for s in near, far:
            try: s.shutdown(socket.SHUT_RDWR) if s is far or not cut or len(self.done) % 2 == 0 else None
            except OSError: pass
            s.close()
    def report(self):
        """The cuts, and how many seconds after each one the caller was back."""
        return "".join(f"cut {part} {nth}\n" for part, nth in self.done) + "".join(f"away {back - cut:.1f}\n" for cut, back in zip(self.went, self.came[2:]))

def run(client, transactions, seconds, window, drops, honest, slot_ms=20, more=(), cuts=(), dead=False):
    log = tempfile.TemporaryFile("w+"); server = subprocess.Popen([SERVER, "0", transactions, "a-test-token", str(window), str(drops), str(slot_ms), honest], stdout=log)
    try:
        for _ in range(100):  # until it listens, on a port that it found free itself
            port = re.search(r"^port (\d+)\n", os.pread(log.fileno(), 100, 0).decode())
            if port or server.poll() is not None: break
            time.sleep(0.1)
        assert port, "the server does not start"; port = int(port[1])
        cutter = Cutter(port, cuts, dead) if cuts else None; port = cutter.port if cutter else port
        run = lambda token, secs, *more: subprocess.run([client, str(int(secs)), f"http://127.0.0.1:{port}", *more], capture_output=True, text=True, env=os.environ | {"YELLOWSTONE_TOKEN": token})
        wrong = run("wrong", 2); assert wrong.returncode == 1 and "no such token" in wrong.stderr, wrong.stderr
        assert "wrong" not in wrong.stderr and "127.0.0.1" not in wrong.stderr
        p = run("a-test-token", seconds, *more)
        if cutter: cutter.listener.close()
    finally: server.terminate(); server.wait()
    log.seek(0); text = log.read()
    return p, text + cutter.report() if cutter else text

def base58(hex_text):
    n, out = int(hex_text, 16), ""
    while n: n, i = divmod(n, 58); out = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[i] + out
    return "1" * ((len(hex_text) - len(hex_text.lstrip("0"))) // 2) + out

def token_changes(t, wallet):
    """What a prepared transaction did to a wallet's token accounts: the token, and the amount before and after."""
    before, after = ({b[0]: b for b in t["meta"][name] if b[2] == wallet} for name in ("tokens_before", "tokens_after"))
    amount = lambda side, i: int(side[i][3]) if i in side else 0
    return [((before.get(i) or after.get(i))[1], amount(before, i), amount(after, i)) for i in sorted({*before, *after}) if amount(before, i) != amount(after, i)]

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
    calm, shaky = start(seconds + 32, 100_000, 6, "honest"), start(seconds + 32, 100_000, 2, "honest-shaky")
    # the wallet that got or gave tokens most often in transactions that do not name it
    all_of_them = [json.loads(l) for l in open(path)]; fine_ones = [t for t in all_of_them if not t["meta"]["failed"]]
    unnamed = collections.Counter(w for t in fine_ones for w in {b[2] for b in t["meta"]["tokens_before"] + t["meta"]["tokens_after"]} - {None, *t["all_keys"]} if token_changes(t, w))
    wallet = unnamed.most_common(1)[0][0]; holder = start(seconds, 100_000, 3, "honest-loud", more=[f"wallet:{wallet}"])
    pings = start(seconds + 32, 100_000, 1, "honest-pings")
    # the server only sends, and what is between the caller and it cuts
    cuts = [[("transaction middle", 20), ("frame", 6), ("settings", 0), ("slot length", 9)], [("slot end", 30), ("headers", 0), ("transaction start", 5), ("transaction last byte", 2)],
            [("transaction end", 11), ("no message", 0), ("slot start", 1), ("slot last byte", 0)], [("ping end", 2), ("transaction length", 0), ("frame", 0), ("transaction middle", 0)]]
    cut = [(c, False, start(seconds + 12, 100_000, 0, "honest", cuts=c)) for c in cuts]
    # and one that nobody closes, in the middle of a message: the caller has nothing to go by but the time
    cut += [(c, True, start(seconds + 32, 100_000, 0, "honest", cuts=c, dead=True)) for c in ([("transaction middle", 20)],)]
    # a short time away, and then a server that is slow to answer while its oldest slot moves on
    faults = [(window, start(35, window, 1, "honest-shaky", slot_ms=50)) for window in (150, 100)]
    late = [(window, start(seconds, window, 1, "honest-late")) for window in (150, 100)]
    limited = [(name, start(seconds, window, 4, honest)) for name, window, honest in (("a server that keeps 5 slots", 5, "honest"), ("a server that cannot start from a slot", 100_000, "old"))]
    loud = start(9, 100_000, 3, "honest-loud", more=[f"account:{programs[0]}"])
    p, log = calm.result(); got = p.stdout.splitlines()
    ends = collections.Counter(l.split(" in way ")[1] for l in log.splitlines() if " in way " in l)
    print(f"6 drops {dict(ends)}: {len(got)} trades, {'the same ones in the same order' if got == want else 'NOT the same'}; notes: {dict(collections.Counter(l.split(',')[0] for l in p.stderr.splitlines()))}; {log.count('pings from') and log.splitlines()[-1]}")
    bad += got != want or "missing" in p.stderr or sum(ends.values()) != 6
    if got != want: print("  missing", [w for w in want if w not in got][:2], "extra", [g for g in got if g not in want][:2], "repeated", len(got) - len(set(got)))
    p, log = shaky.result(); got = p.stdout.splitlines(); refused = log.count("refused call")
    fine = got == want and "missing" not in p.stderr and refused == 4 and log.count(" in way ") == 2
    print(f"a server that fails when it is asked to go on: 2 drops, {refused} failures, {len(got)} trades, {'the same ones in the same order' if fine else 'WRONG'}"); bad += not fine
    p, log = pings.result(); got = p.stdout.splitlines()
    fine = got == want and "missing" not in p.stderr and "in way 4" in log and p.stderr.count("back after") == 1
    print(f"a server that sends pings but no slots: {len(got)} trades, {'the same ones in the same order' if fine else 'WRONG'}"); bad += not fine
    for places, dead, one in cut:
        p, log = one.result(); got = p.stdout.splitlines(); made = re.findall(r"^cut (.*) (\d+)$", log, re.M); away = [float(s) for s in re.findall(r"^away (\S+)$", log, re.M)]
        # a cut is seen at once, and a dead connection after `silent_ms`, which is 30 seconds
        soon = len(away) == len(places) and all(29 < s < 34 if dead else s < 10 for s in away)
        fine = got == want and "missing" not in p.stderr and made == [(part, str(nth)) for part, nth in places] and soon
        print(f"{'dead' if dead else 'cut'} at {', '.join(f'{part} {nth}' for part, nth in made)}: back after {', '.join(map(str, away))} s, {len(got)} trades, {'the same ones in the same order' if fine else 'WRONG'}"); bad += not fine
    for name, runs, most in (("two short faults", faults, {150: 0, 100: 25}), ("away for longer than the server keeps", late, {150: 1_000, 100: 1_000})):
        for window, one in runs:
            p, log = one.result(); got = p.stdout.splitlines(); calls = [c for c in re.findall(r"^call \d+ from_slot (\S+) at (\d+)", log, re.M)][1:]; spans = [(int(a), int(b)) for a, b in re.findall(r"from slot (\d+) to slot (\d+)", p.stderr)]
            # what came after the last call, which must have asked for what the server still had
            now = int(calls[-1][1]) if calls else 0; asked = int(re.sub(r"\D", "", calls[-1][0]) or 0) if calls else 0; lost = [w for w in want[:want.index(got[-1]) + 1] if w not in got] if got else want
            untold = [w for w in lost if not any(a <= int(w.split("\t")[1]) <= b for a, b in spans)]; told = not untold; missed = sum(b - a for a, b in spans)
            fine = got and told and len(got) == len(set(got)) and all(c[0] != "None" for c in calls) and (missed == 0 or now - asked > window - 30) and missed <= most[window]
            print(f"{name}, and a server that keeps {window} slots: {len(got)} trades, back at slot {now} from slot {asked or 'none'}, {len(spans)} gaps of {missed} slots, {len(lost)} lost, {'right' if fine else 'WRONG'}"); bad += not fine
            if untold: print("  lost and in no gap, from slots", sorted({int(w.split("\t")[1]) for w in untold}), "with gaps", spans)
    for name, one in limited:
        p, log = one.result(); got = p.stdout.splitlines(); gaps = [l for l in p.stderr.splitlines() if "missing" in l]
        spans = [(int(l.split("from slot ")[1].split(" ")[0]), int(l.split("to slot ")[1])) for l in gaps]
        lost = [w for w in want if w not in got]; told = all(any(a <= int(w.split("\t")[1]) <= b for a, b in spans) for w in lost)
        fine = told and got == [w for w in want if w in got] and len(got) == len(set(got)) and gaps
        print(f"{name}: {len(got)} trades and {len(gaps)} gaps, {len(lost)} lost and {'every one is in a gap' if told else 'NOT all in gaps'}, {'in order and none twice' if fine else 'WRONG'}"); bad += not fine
    p, log = holder.result(); got = collections.Counter(p.stdout.splitlines())
    expected = collections.Counter(f"wallet\t{t['slot']}\t{base58(t['signatures'][0])}\t{wallet}\t{mint}\t{a}\t{b}" for t in fine_ones for mint, a, b in token_changes(t, wallet))
    fine = got == expected and "missing" not in p.stderr and "token_accounts: Some(BalanceChanged)" in log
    print(f"a wallet by its token accounts: {sum(got.values())} changes, {unnamed[wallet]} transactions do not name it, {'each once' if fine else 'WRONG'}; {p.stderr.count('back after')} drops"); bad += not fine
    # an account that changes in every slot, through three drops
    p, log = loud.result(); lines = [l.split("\t") for l in p.stdout.splitlines()]; at = [int(l[1]) for l in lines]
    fine = len(at) > 200 and at == list(range(at[0], at[0] + len(at))) and all(l[0] == "account" and l[2] == programs[0] and int(l[3]) == 2 * int(l[1]) and l[4] == "8" for l in lines) and "missing" not in p.stderr
    print(f"an account: {len(at)} changes in {len(at)} slots, {'each once and in order' if fine else 'WRONG'}; {p.stderr.count('back after')} drops"); bad += not fine
    print("nothing is wrong" if not bad else "something is wrong"); sys.exit(1 if bad else 0)
