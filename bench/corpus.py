"""Turns mainnet.json (from tools/compare.py) into the flat files every benchmark reads.
Run: python3 bench/corpus.py FOLDER_WITH_MAINNET_JSON OUT_FOLDER"""
import base64, json, os, struct, sys
from solders.transaction import VersionedTransaction
src, out = sys.argv[1:]; os.makedirs(out, exist_ok=True)
txs = [base64.b64decode(t["tx"]) for t in json.load(open(os.path.join(src, "mainnet.json")))]
keys, sigs = {}, {}
for t in txs:
    v = VersionedTransaction.from_bytes(t)
    for k in v.message.account_keys: keys[bytes(k)] = 1
    for s in v.signatures: sigs[bytes(s)] = 1
keys, sigs = list(keys)[:1024], list(sigs)[:512]
w = lambda n, b: open(os.path.join(out, n), "wb").write(b)
w("keys.bin", b"".join(keys)); w("sigs.bin", b"".join(sigs))
w("txs.bin", b"".join(struct.pack("<I", len(t)) + t for t in txs))
print(len(keys), "addresses,", len(sigs), "signatures,", len(txs), "transactions,", sum(map(len, txs)), "bytes")
