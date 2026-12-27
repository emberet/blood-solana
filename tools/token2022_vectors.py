"""Makes testdata/token2022.tsv and token2022_fees.tsv, with what Token-2022's own Rust code reads.

    (cd tools/token2022 && cargo build --release --target-dir /tmp/token2022-target)
    python3 tools/token2022_vectors.py /tmp/token2022-target/release/token2022 testdata MINT [MINT ...]

It downloads the real mints given, adds 120 made-up mints and accounts, and saves each as base64 with
the official description of it.
"""
import subprocess, sys
from trade_data import rpc

tool, folder, mints = sys.argv[1], sys.argv[2], sys.argv[3:]
run = lambda *args, text=None: subprocess.run([tool, *args], input=text, capture_output=True, text=True, check=True).stdout
real = []
for i in range(0, len(mints), 100):
    for mint, a in zip(mints[i:i + 100], rpc("getMultipleAccounts", [mints[i:i + 100], {"encoding": "base64", "commitment": "finalized"}])["result"]["value"]):
        if a is None or a["owner"] != "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": raise SystemExit(f"{mint} is not a Token-2022 mint")
        real.append(a["data"][0])
described = run("describe", text="\n".join(real) + "\n" + run("make", "120"))
assert "refused" not in described
open(f"{folder}/token2022.tsv", "w").write(described)
open(f"{folder}/token2022_fees.tsv", "w").write(run("fees"))
print(len(real), "real mints and", len(described.splitlines()) - len(real), "made-up ones")
