"""Compares this library with Solana's own code, through solders, on real and damaged transactions.

    blood build examples.inspect.main -o /tmp/inspect
    python3 tools/compare.py /tmp/inspect /tmp/solana-compare

Downloads two recent mainnet blocks into the folder the first time. Needs `pip install solders`.
"""
import base64, collections, gzip, json, os, random, subprocess, sys, urllib.request
from solders.message import MessageV0, MessageV1
from solders.transaction import VersionedTransaction

URL = "https://api.mainnet-beta.solana.com"
inspect, folder = sys.argv[1], sys.argv[2]
os.makedirs(folder, exist_ok=True)
path = os.path.join(folder, "mainnet.json")

def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    headers = {"Content-Type": "application/json", "Accept-Encoding": "gzip", "User-Agent": "rpc-client"}
    with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=40) as r:
        data = r.read()
        return json.loads(gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data)["result"]

if not os.path.exists(path):
    slot, txs = rpc("getSlot", [{"commitment": "finalized"}]) - 40, []
    for s in (slot, slot + 1):
        block = rpc("getBlock", [s, {"encoding": "base64", "transactionDetails": "full", "maxSupportedTransactionVersion": 1, "rewards": False}])
        for t in (block or {"transactions": []})["transactions"]:
            logs = [l for l in (t["meta"] or {}).get("logMessages") or [] if l.startswith("Program data: ")]
            txs.append({"tx": t["transaction"][0], "version": t.get("version"), "logs": logs})
    json.dump(txs, open(path, "w"))

opt = lambda x: "-" if x is None else str(x)

def describe(raw):
    """The same line examples/inspect.blood prints."""
    t = VersionedTransaction.from_bytes(raw); m = t.message; h = m.header
    v = "1" if isinstance(m, MessageV1) else "0" if isinstance(m, MessageV0) else "legacy"
    s = f"v={v};h={h.num_required_signatures},{h.num_readonly_signed_accounts},{h.num_readonly_unsigned_accounts};s="
    s += "".join(f"{x}," for x in t.signatures) + ";k=" + "".join(f"{x}," for x in m.account_keys)
    s += f";b={m.lifetime_specifier if v == '1' else m.recent_blockhash};i="
    s += "".join(f"{i.program_id_index}:{bytes(i.accounts).hex()}:{bytes(i.data).hex()}," for i in m.instructions) + ";l="
    if v == "0":
        s += "".join(f"{l.account_key}:{bytes(l.writable_indexes).hex()}:{bytes(l.readonly_indexes).hex()}," for l in m.address_table_lookups)
    c = m.config if v == "1" else None
    return s + ";c=" + (",".join(map(opt, (c.priority_fee, c.compute_unit_limit, c.loaded_accounts_data_size_limit, c.heap_size))) if c else "-,-,-,-")

def reference(raw):
    try: return describe(raw)
    except BaseException as e: return f"error: {type(e).__name__}"  # solders can panic, which is not an Exception

def ours(raws):
    text = "".join(base64.b64encode(r).decode() + "\n" for r in raws)
    out = subprocess.run([inspect], input=text, capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(raws), (len(out), len(raws))
    return out

def damage(b):
    b = bytearray(b); k = random.random()
    if k < .25: return bytes(b[:random.randrange(1, len(b))])
    if k < .35: return bytes(b + random.randbytes(random.randint(1, 70)))
    for _ in range(random.randint(1, 3)):
        # half of the damage goes to the first bytes, where the counts are
        i = random.randrange(min(len(b), 180)) if random.random() < .5 else random.randrange(len(b))
        b[i] = random.choice([0, 1, 127, 128, 129, 130, 255, random.randrange(256), b[i] ^ (1 << random.randrange(8))])
    return bytes(b)

data = json.load(open(path)); real = [base64.b64decode(t["tx"]) for t in data]
wrong = sum(a != reference(r) for a, r in zip(ours(real), real))
print(f"real: {len(real)} transactions {dict(collections.Counter(str(t['version']) for t in data))}, {wrong} differ")

random.seed(11); bad = [damage(random.choice(real)) for _ in range(20000)]; seen = collections.Counter()
for a, r in zip(ours(bad), bad):
    b = reference(r); ea, eb = a.startswith("error"), b.startswith("error")
    seen["same contents" if a == b and not ea else "both refuse" if ea and eb else f"only Blood refuses, {a[7:]}" if ea else "ONLY SOLANA REFUSES" if eb else "DIFFERENT CONTENTS"] += 1
for k, n in seen.most_common(): print(f"damaged: {n} {k}")
sys.exit(1 if wrong or seen["ONLY SOLANA REFUSES"] or seen["DIFFERENT CONTENTS"] else 0)
