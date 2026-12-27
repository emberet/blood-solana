"""Test data for messages with address lookup tables, from solders.
Run: python3 tools/lookup_vectors.py > core/lookup_vectors_tests.blood"""
import hashlib, random, struct
from solders.address_lookup_table_account import AddressLookupTable, AddressLookupTableAccount
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.message import MessageV0, to_bytes_versioned
from solders.pubkey import Pubkey

random.seed(11)
K = lambda n: Pubkey(hashlib.sha256(bytes([n])).digest())
SYSTEM = Pubkey(bytes(32))
b = lambda x: str(x).lower()
arr = lambda d: "[" + ", ".join(map(str, d)) + "]"
out = ["""// Generated from solders, which wraps Solana's own Rust code.
namespace solana.lookup_vectors

priv fn key(n: u8) -> solana.Pubkey { solana.Pubkey { bytes: std.crypto.sha256([n]) } }

priv fn meta(n: u8, signer: bool, writable: bool) -> solana.AccountMeta { solana.AccountMeta { key: key(n), signer, writable } }

priv fn ix(program: solana.Pubkey, move accounts: Vec<solana.AccountMeta>, move data: Vec<u8>) -> solana.Instruction {
    solana.Instruction { program, accounts, data }
}

/// Table number `n`, holding `keys`.
priv fn table(n: u8, keys: [u8]) -> solana.LookupTable {
    let addresses: Vec<solana.Pubkey> = []
    for k in keys { addresses.push(key(k)) }
    solana.LookupTable { key: key(n), addresses }
}

priv fn built(ixs: [solana.Instruction], tables: [solana.LookupTable]) -> str fails { solana.BuildError } {
    std.enc.hex_str(solana.Message.build_with_tables(key(0), ixs, key(200), tables)?.to_bytes())
}
"""]

def case(name, ixs, tables):
    """ixs: (program or None for System, [(key, signer, writable)], data). tables: (number, [key])."""
    real = [Instruction(SYSTEM if p is None else K(p), bytes(d), [AccountMeta(K(k), s, w) for k, s, w in ms]) for p, ms, d in ixs]
    luts = [AddressLookupTableAccount(K(n), [K(k) for k in ks]) for n, ks in tables]
    m = MessageV0.try_compile(K(0), real, luts, Hash(bytes(K(200))))
    src = [f"        ix({'solana.ids.SYSTEM' if p is None else f'key({p})'}, [{', '.join(f'meta({k}, {b(s)}, {b(w)})' for k, s, w in ms)}], {arr(d)})" for p, ms, d in ixs]
    tab = [f"        table({n}, {arr(ks)})" for n, ks in tables]
    out.append(f'test "lookup: {name}" {{\n    let ixs: Vec<solana.Instruction> = [\n' + "\n".join(src) + "\n    ]\n    let tables: Vec<solana.LookupTable> = [\n" + "\n".join(tab) + f'\n    ]\n    assert built(ixs, tables)? == "{to_bytes_versioned(m).hex()}"\n}}\n')
    return m

R = lambda k: (k, False, False)
W = lambda k: (k, False, True)
S = lambda k: (k, True, False)
SW = lambda k: (k, True, True)
case("accounts move to the table, writable ones first", [(100, [W(1), R(2), W(3), R(4)], [7])], [(150, [4, 3, 2, 1])])
case("signers, called programs and the payer stay", [(100, [SW(1), S(2), W(0), W(3)], []), (101, [R(100), R(5)], [])], [(150, [0, 1, 2, 3, 5, 100, 101])])
case("an account signs or is written if any instruction says so", [(100, [R(1), R(2)], []), (100, [W(1), S(2)], [])], [(150, [1, 2])])
case("the first table that has an account gets it", [(100, [W(1), R(2), W(3)], [])], [(150, [9, 1]), (151, [1, 2, 3]), (152, [3, 2])])
m = case("a table nothing moves to is left out", [(100, [W(1), R(2)], [])], [(150, [9, 8]), (151, []), (152, [2]), (153, [100, 0])])
assert len(m.address_table_lookups) == 1
case("an address listed twice counts where it comes first", [(100, [W(1), R(2)], [])], [(150, [9, 2, 1, 2, 1])])
case("each table loads its writable accounts before any loads to read", [(100, [R(1), W(2), R(3), W(4), R(5), W(6)], [1, 2])], [(151, [1, 2]), (150, [3, 4]), (152, [5, 6])])
m = case("the nonce account stays", [(None, [W(1), R(2), S(3)], [4, 0, 0, 0]), (100, [W(4), R(2)], [])], [(150, [1, 2, 3, 4])])
assert K(1) in m.account_keys
m = case("a nonce that is not in the first instruction moves", [(100, [W(4)], []), (None, [W(1), R(2), S(3)], [4, 0, 0, 0])], [(150, [1, 2, 3, 4])])
assert K(1) not in m.account_keys
case("without tables it is an ordinary message", [(100, [W(1), R(2)], [3])], [])
for n in range(12):
    ixs = [(random.randint(100, 104), [(random.randint(0, 40), random.random() < .15, random.random() < .5) for _ in range(random.randint(0, 14))], random.randbytes(random.choice([0, 1, 9, 40]))) for _ in range(random.randint(1, 5))]
    tables = [(150 + t, [random.choice([random.randint(0, 40), random.randint(0, 40), random.randint(41, 104)]) for _ in range(random.choice([0, 3, 20, 60]))]) for t in range(random.randint(1, 4))]
    case(f"random message {n}", ixs, tables)

def account(owner, keys, deactivation=2**64 - 1):
    d = struct.pack("<IQQB", 1, deactivation, 123456, 0) + (b"\x01" + bytes(owner) if owner else b"\x00")
    d = d.ljust(56, b"\0") + b"".join(bytes(K(k)) for k in keys)
    assert AddressLookupTable.deserialize(d).addresses == [K(k) for k in keys]
    return d.hex()
rows = [("with an owner", account(K(77), [1, 2, 3]), [1, 2, 3]), ("frozen", account(None, [9]), [9]), ("empty", account(K(77), []), []), ("being closed", account(K(77), [4, 5], 99), [4, 5])]
out.append('test "lookup: reads the accounts Solana\'s own code reads" {\n' + "\n".join(f'    // {name}\n    assert solana.LookupTable.parse(key(150), std.enc.hex_decode_vec("{h}")?) == .Some(table(150, {arr(ks)}))' for name, h, ks in rows) + "\n}")
print("\n".join(out))
