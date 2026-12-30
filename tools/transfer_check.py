"""Checks the transfers this library reads against the balances that the chain recorded.

    blood build examples.transfers.main -o /tmp/transfers
    python3 tools/transfer_check.py /tmp/transfers testdata/trades/*.jsonl

For each token and each owner in a saved transaction, what came by transfers less what left must be exactly
what all accounts of that owner gained or lost, to the last unit. It reads the balances itself and nothing
about instructions, so it cannot repeat a mistake in those. A transfer whose amount is not known is counted,
and its two sides are not compared. Neither is a transaction from before 14 December 2021, when servers did
not say yet who owns a token account. Fees that a token kept come from its mint, which has no balance.

SOL is not compared: programs can move it without an instruction that says so.
"""
import base64, collections, json, re, subprocess, sys

SOL = "So11111111111111111111111111111111111111112"

def units(text, decimals):
    """The whole number behind an amount. No arithmetic with fractions."""
    if text.endswith(" units"): return int(text[:-6])
    whole, _, rest = text.partition("."); assert len(rest) <= decimals, (text, decimals)
    return int(whole + rest.ljust(decimals, "0"))

def balances(result):
    """What each owner gained of each token, and the decimals."""
    meta = result["meta"]; change, decimals = collections.Counter(), {}
    for name, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for b in meta[name] or []:
            decimals[b["mint"]] = b["uiTokenAmount"]["decimals"]
            change[b["owner"], b["mint"]] += sign * int(b["uiTokenAmount"]["amount"])
    return change, decimals

def main(program, files):
    seen, bad, done = collections.Counter(), 0, set()
    for path in files:
        text = subprocess.run([program, "--saved", path], capture_output=True, text=True, check=True).stdout
        moved = collections.defaultdict(list)
        for l in text.splitlines():
            time, a, b, amount, name, mint, notes, signature = l.split("\t"); moved[signature].append((a, b, amount, mint, notes))
        for line in open(path):
            if not line.strip(): continue
            result = json.loads(line)["result"]
            if not result: continue
            signature = signature_of(result)
            if signature in done: continue
            done.add(signature)
            if result["meta"]["err"] is not None:
                if moved[signature]: bad += 1; print(f"{signature}: transfers in a transaction that failed")
                continue
            if any(not b.get("owner") for side in ("preTokenBalances", "postTokenBalances") for b in result["meta"][side] or []): seen["transactions from before servers said who owns an account, not compared"] += 1; continue
            change, decimals = balances(result); ours, unsure = collections.Counter(), set()
            for a, b, amount, mint, notes in moved[signature]:
                if mint == SOL: seen["of SOL, not compared"] += 1; continue
                if amount == "not known" or "not known" in notes or mint == "not known": seen["with something not known"] += 1; unsure |= {(a, mint), (b, mint)}; continue
                n = units(amount, decimals.get(mint, 0)); arrived = re.search(r"([\d.]+(?: units)?) arrived", notes); seen["compared"] += 1
                if a not in ("new tokens", f"account {mint}"): ours[a, mint] -= n
                if b != "burned": ours[b, mint] += units(arrived[1], decimals.get(mint, 0)) if arrived else n
            for (who, mint), n in change.items():
                if mint == SOL or (who, mint) in unsure: continue
                if n: seen["owners' balances that changed"] += 1
                if ours[who, mint] != n: bad += 1; print(f"{signature}: {who} got {n} of {mint}, and the transfers say {ours[who, mint]}")
            for (who, mint), n in ours.items():
                if n and (who, mint) not in change and (who, mint) not in unsure: bad += 1; print(f"{signature}: the transfers give {who} {n} of {mint}, which has no such balance")
    print(f"{len(done)} transactions:", ", ".join(f"{n} {k}" for k, n in seen.most_common()))
    print("nothing is wrong" if not bad else f"{bad} problems"); return 1 if bad else 0

def signature_of(result):
    """The first signature, from the transaction's bytes: at the front, or for v1 at the end."""
    data = base64.b64decode(result["transaction"][0]); first = data[-64 * data[1]:][:64] if data[0] == 0x81 else data[1:65]
    n, out = int.from_bytes(first, "big"), ""
    while n: n, k = divmod(n, 58); out = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[k] + out
    return "1" * (64 - len(first.lstrip(b"\0"))) + out

if __name__ == "__main__":
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2:]))
