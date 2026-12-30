"""Reads the names of tokens a second time, in Python, and compares.

    python3 tools/name_check.py program > examples/names.blood && blood build examples.names.main -o /tmp/names
    python3 tools/name_check.py check /tmp/names mints.txt   # one mint on each line
    python3 tools/name_check.py save testdata MINT ...       # makes names.jsonl and names_expected.tsv

`check` runs `Endpoint.token_names` on all the mints at once, reads the same accounts itself, and asks Jupiter's
token list, which needs no key, for its names. It exits with 1 only if the first two differ: Jupiter can name a
token otherwise, and does not know them all. Delete examples/names.blood afterwards.

The accounts come from Solana's public server, or the one in SOLANA_RPC_URL. Needs `pip install solders`, whose
Rust code finds the addresses. The layouts are from `state/metadata.rs` and `state/data.rs` of Metaplex's
mpl-token-metadata at 99fe7d1, and `interface/src/extension` of solana-program/token-2022.
"""
import base64, collections, json, os, struct, subprocess, sys, tempfile, time, urllib.error, urllib.request
from solders.pubkey import Pubkey

URL = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
JUPITER = "https://lite-api.jup.ag/tokens/v2/search?query="
TOKEN, TOKEN_2022 = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
METAPLEX = Pubkey.from_string("metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s")

PROGRAM = '''/// Made by tools/name_check.py, which reads what this prints. Not for keeping.
namespace examples.names

priv fn hex(text: str) -> str {
    let out = ""
    for b in std.bytes.of_str(text) {
        for d in [b / 16, b % 16] { out.push_byte(if d < 10 { 48 + d } else { 87 + d }) }
    }
    out
}

priv fn asked(mints: [solana.Pubkey]) -> str needs { http.Client, std.sys.Env } fails { solana.rpc.Error } {
    let out = ""
    let server = solana.rpc.Endpoint.new(std.sys.Env.var("SOLANA_RPC_URL") ?? solana.rpc.MAINNET)
    for found in server.token_names(mints)? {
        if found is .Some(n) { out.push("${n.mint}\\t${hex(n.name)}\\t${hex(n.symbol)}\\t${hex(n.uri)}\\n") } else { out.push("none\\n") }
    }
    out
}

pub fn main() -> u8 needs { std.sys.Env, std.sys.Fs, std.sys.Stdio } fails { solana.base58.Error, std.sys.IoError, std.Malformed } {
    let mints: Vec<solana.Pubkey> = []
    for line in std.text.split(std.sys.Fs.read_text(std.os.args()[0])?, "\\n") { if !line.is_empty() { mints.push(solana.Pubkey.parse(line)?) } }
    match try { provide { solana.rpc.Host } { asked(mints)? } } {
        .Ok(text) => {
            std.sys.Stdio.write_out(text)?
            0
        }
        .Err(e) => {
            std.sys.Stdio.eprintln("$e")
            1
        }
    }
}
'''

def fetch(request):
    for wait in range(1, 10):
        try:
            with urllib.request.urlopen(request, timeout=60) as r: return r.read().decode()
        except (urllib.error.URLError, TimeoutError, ConnectionError): time.sleep(wait)
    raise SystemExit("the server keeps refusing")

def accounts(addresses):
    """The reply as it came, and each account's owner and bytes."""
    params = [addresses, {"encoding": "base64", "commitment": "finalized"}]
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts", "params": params}).encode()
    text = fetch(urllib.request.Request(URL, body, {"Content-Type": "application/json", "User-Agent": "rpc-client"}))
    found = json.loads(text)["result"]["value"]; assert len(found) == len(addresses)
    return text.strip(), [a and (a["owner"], base64.b64decode(a["data"][0])) for a in found]

def texts(data, at):
    """Name, symbol and link: each has four bytes for its length. An error if one does not fit or is not UTF-8."""
    out = []
    for _ in range(3):
        size, = struct.unpack_from("<I", data, at); at += 4
        if at + size > len(data): raise ValueError("past the end")
        out.append(data[at:at + size].decode("utf-8")); at += size
    return out

def of_mint(owner, data, mint):
    """What kind of mint it is, and its own name if it has one."""
    if owner not in (TOKEN, TOKEN_2022): return "not a token program's", None
    if len(data) == 82: return ("plain", None) if data[45] == 1 else ("not a mint", None)
    if owner == TOKEN or len(data) < 166 or data[165] != 1: return "not a mint", None
    at, parts = 166, {}
    while at + 4 <= len(data):
        kind, size = struct.unpack_from("<HH", data, at)
        if kind == 0: break
        parts[kind] = data[at + 4:at + 4 + size]; at += 4 + size
    pointer = parts[18][32:64] if 18 in parts and any(parts[18][32:64]) else None
    if pointer and pointer != bytes(mint): return ("points to Metaplex" if pointer == bytes(place(mint)) else "points elsewhere"), None
    if 19 in parts and parts[19][32:64] == bytes(mint): return "own", texts(parts[19], 64)
    return ("points to itself, but has none" if pointer else "no pointer"), None

def place(mint): return Pubkey.find_program_address([b"metadata", bytes(METAPLEX), bytes(mint)], METAPLEX)[0]

def read(mints):
    """The replies, and for each different mint where its name was found, or why there is none, and the name."""
    replies, out, mints = [], {}, list(dict.fromkeys(mints))
    for i in range(0, len(mints), 100):
        part = mints[i:i + 100]; text, found = accounts(part); replies.append(text); left = []
        for mint, a in zip(part, found):
            try: how, name = of_mint(*a, Pubkey.from_string(mint)) if a else ("no account", None)
            except (ValueError, struct.error) as e: how, name = f"damaged: {e}", None
            out[mint] = how, name
            if how in ("plain", "no pointer", "points to Metaplex"): left.append(mint)
        if not left: continue
        text, found = accounts([str(place(Pubkey.from_string(m))) for m in left]); replies.append(text)
        for mint, a in zip(left, found):
            if not a: continue
            owner, data = a
            if owner != str(METAPLEX) or data[:1] != b"\x04" or data[33:65] != bytes(Pubkey.from_string(mint)): out[mint] = "Metaplex account does not fit", None; continue
            try: out[mint] = "metaplex", [t.rstrip("\0") for t in texts(data, 65)]
            except (ValueError, struct.error) as e: out[mint] = f"damaged: {e}", None
    return replies, out

def jupiter(mints):
    """Name and symbol in Jupiter's list, for the mints it knows."""
    out = {}
    for i in range(0, len(mints), 100):
        for t in json.loads(fetch(urllib.request.Request(JUPITER + ",".join(mints[i:i + 100]), headers={"User-Agent": "Mozilla/5.0"}))): out[t["id"]] = t["name"], t["symbol"]
        time.sleep(1)
    return out

def outside(names):
    """Prints how Jupiter's list compares. Spaces around a name are not compared, because it leaves them out."""
    known, count = jupiter(list(names)), collections.Counter()
    for mint, (how, name) in names.items():
        listed = known.get(mint)
        if not listed: word = "not in its list"
        elif not name: word = "listed, but no name found here" if any(listed) else "no name in either"
        else: word = "same" if [t.strip() for t in listed] == [t.strip() for t in name[:2]] else "differs"
        count[word] += 1
        if word in ("differs", "listed, but no name found here") or len(names) < 30: print(f"  {mint} {how}: {word}: {name and name[:2]} {listed or ''}")
    print("Jupiter's list:", dict(count))

def save(folder, mints):
    replies, names = read(mints); assert len(replies) == 2 and len(mints) == len(names)
    rows = [[m, how if name else "none", *(name or ["", "", ""])] for m, (how, name) in names.items()]
    assert not any(c in t for r in rows for t in r for c in "\t\n")
    open(f"{folder}/names.jsonl", "w").write("".join(r + "\n" for r in replies))
    open(f"{folder}/names_expected.tsv", "w").write("".join("\t".join(r) + "\n" for r in rows))
    outside(names)

def check(program, path):
    mints = open(path).read().split(); left, names, tries = mints, {}, 0
    # a mint can come or go between the two readings, so those that differ are read again, both ways
    while left and tries < 6:
        tries += 1
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
            f.write("\n".join(left)); f.flush(); _, now = read(left)
            got = subprocess.run([program, f.name], stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()
        assert len(got) == len(left), len(got); names |= now; bad = []
        for mint, line in zip(left, got):
            ours = None if line == "none" else [bytes.fromhex(x).decode() for x in line.split("\t")[1:]]
            if ours != now[mint][1] or ours and line.split("\t")[0] != mint: bad.append(mint); print(f"{mint} differs, try {tries}: {ours}, and here {now[mint]}")
        left = bad
    print(f"{len(mints)} mints asked, {len(names)} different:", dict(collections.Counter(how for how, _ in names.values())))
    outside(names); print("nothing is wrong" if not left else f"{len(left)} problems"); return 1 if left else 0

if __name__ == "__main__":
    if sys.argv[1] == "program": print(PROGRAM, end="")
    elif sys.argv[1] == "save": save(sys.argv[2], sys.argv[3:])
    else: sys.exit(check(*sys.argv[2:4]))
