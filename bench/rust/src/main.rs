//! The Rust side of the benchmark. See ../README.md for what each operation is.
use agave_transaction_view::transaction_view::TransactionView;
use solana_address::Address;
use solana_instruction::{AccountMeta, Instruction};
use solana_message::{VersionedMessage, v0};
use solana_transaction::versioned::VersionedTransaction;
use std::{hint::black_box, str::FromStr, time::Instant};

const TOKEN: &str = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const ATA: &str = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL";

/// Reads every byte of an output, so no side can skip work the caller would need.
#[inline(always)]
fn fold(b: &[u8]) -> u64 {
    let mut x = b.len() as u64;
    let (words, rest) = b.as_chunks::<8>();
    for w in words { x ^= u64::from_le_bytes(*w); }
    for r in rest { x ^= *r as u64; }
    x
}

struct Out { hash: bool, rounds: usize }
impl Out {
    /// `timed` does one item and returns a number that depends on all of its output.
    /// `bytes` gives the output of one item for the parity hash.
    fn run(&self, op: &str, lib: &str, n: usize, timed: impl Fn(usize) -> u64, bytes: impl Fn(usize) -> Vec<u8>) {
        if self.hash {
            let mut h = 0xcbf29ce484222325u64;
            for i in 0..n { for b in bytes(i) { h = (h ^ b as u64).wrapping_mul(0x100000001b3); } }
            println!("{op} {lib} {h:016x}");
            return;
        }
        let pass = |reps: usize| { let t = Instant::now(); let mut a = 0u64; for _ in 0..reps { for i in 0..n { a = a.wrapping_add(timed(i)); } } black_box(a); t.elapsed().as_nanos() as f64 };
        let reps = ((4e6 / pass(1).max(1.0)).ceil() as usize).max(1);
        for _ in 0..self.rounds { println!("{op} {lib} {:.3}", pass(reps) / (reps * n) as f64); }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let read = |f: &str| std::fs::read(format!("{}/{f}", a[1])).unwrap();
    let o = Out { hash: a[2] == "hash", rounds: a[2].parse().unwrap_or(0) };
    let keys: Vec<[u8; 32]> = read("keys.bin").as_chunks::<32>().0.to_vec();
    let sigs: Vec<[u8; 64]> = read("sigs.bin").as_chunks::<64>().0.to_vec();
    let raw = read("txs.bin"); let mut txs: Vec<Vec<u8>> = vec![]; let mut p = 0;
    while p < raw.len() { let n = u32::from_le_bytes(raw[p..p + 4].try_into().unwrap()) as usize; txs.push(raw[p + 4..p + 4 + n].to_vec()); p += 4 + n; }
    let kt: Vec<String> = keys.iter().map(|k| bs58::encode(k).into_string()).collect();
    let st: Vec<String> = sigs.iter().map(|k| bs58::encode(k).into_string()).collect();
    let addr: Vec<Address> = keys.iter().map(|k| Address::from(*k)).collect();
    let (nk, ns, nt) = (keys.len(), sigs.len(), txs.len());

    let e32 = |i: usize| { let mut b = [0u8; 44]; let n = five8::encode_32(&keys[i], &mut b); (b, n as usize) };
    o.run("encode32", "five8", nk, |i| { let (b, n) = e32(i); fold(&b) ^ n as u64 }, |i| { let (b, n) = e32(i); b[..n].to_vec() });
    let e32 = |i: usize| { let mut b = [0u8; 44]; let n = bs58::encode(&keys[i]).onto(&mut b[..]).unwrap(); (b, n) };
    o.run("encode32", "bs58", nk, |i| { let (b, n) = e32(i); fold(&b) ^ n as u64 }, |i| { let (b, n) = e32(i); b[..n].to_vec() });

    o.run("string32", "solana-address", nk, |i| fold(addr[i].to_string().as_bytes()), |i| addr[i].to_string().into_bytes());
    o.run("string32", "bs58", nk, |i| fold(bs58::encode(&keys[i]).into_string().as_bytes()), |i| bs58::encode(&keys[i]).into_string().into_bytes());

    let d32 = |i: usize| { let mut b = [0u8; 32]; five8::decode_32(kt[i].as_bytes(), &mut b).unwrap(); b };
    o.run("decode32", "five8", nk, |i| fold(&d32(i)), |i| d32(i).to_vec());
    o.run("decode32", "solana-address", nk, |i| fold(Address::from_str(&kt[i]).unwrap().as_ref()), |i| Address::from_str(&kt[i]).unwrap().as_ref().to_vec());
    let d32 = |i: usize| { let mut b = [0u8; 32]; bs58::decode(&kt[i]).onto(&mut b).unwrap(); b };
    o.run("decode32", "bs58", nk, |i| fold(&d32(i)), |i| d32(i).to_vec());

    let e64 = |i: usize| { let mut b = [0u8; 88]; let n = five8::encode_64(&sigs[i], &mut b); (b, n as usize) };
    o.run("encode64", "five8", ns, |i| { let (b, n) = e64(i); fold(&b) ^ n as u64 }, |i| { let (b, n) = e64(i); b[..n].to_vec() });
    let e64 = |i: usize| { let mut b = [0u8; 88]; let n = bs58::encode(&sigs[i]).onto(&mut b[..]).unwrap(); (b, n) };
    o.run("encode64", "bs58", ns, |i| { let (b, n) = e64(i); fold(&b) ^ n as u64 }, |i| { let (b, n) = e64(i); b[..n].to_vec() });

    let d64 = |i: usize| { let mut b = [0u8; 64]; five8::decode_64(st[i].as_bytes(), &mut b).unwrap(); b };
    o.run("decode64", "five8", ns, |i| fold(&d64(i)), |i| d64(i).to_vec());
    let d64 = |i: usize| { let mut b = [0u8; 64]; bs58::decode(&st[i]).onto(&mut b).unwrap(); b };
    o.run("decode64", "bs58", ns, |i| fold(&d64(i)), |i| d64(i).to_vec());

    o.run("on_curve", "solana-address", nk, |i| addr[i].is_on_curve() as u64, |i| vec![addr[i].is_on_curve() as u8]);

    let (token, ata) = (Address::from_str(TOKEN).unwrap(), Address::from_str(ATA).unwrap());
    let find = |i: usize| Address::find_program_address(&[addr[i].as_ref(), token.as_ref(), addr[(i + 1) % nk].as_ref()], &ata);
    o.run("find_ata", "solana-address", nk, |i| { let (k, b) = find(i); fold(k.as_ref()) ^ b as u64 }, |i| { let (k, b) = find(i); let mut v = k.as_ref().to_vec(); v.push(b); v });

    // read a transaction in place and look at every instruction
    let walk = |i: usize| { let v = TransactionView::try_new_unsanitized(&txs[i][..]).unwrap(); let mut x = v.static_account_keys().len() as u64 + v.signatures().len() as u64;
        for ix in v.instructions_iter() { x = x.wrapping_mul(31).wrapping_add(ix.program_id_index as u64 + ((ix.accounts.len() as u64) << 8) + ((ix.data.len() as u64) << 20)); } x };
    o.run("tx_view", "agave-transaction-view", nt, walk, |i| walk(i).to_le_bytes().to_vec());

    let shape = |t: &VersionedTransaction| { let m = &t.message; let mut x = (t.signatures.len() + m.static_account_keys().len()) as u64;
        for ix in m.instructions() { x = x.wrapping_mul(31).wrapping_add(ix.program_id_index as u64 + ((ix.accounts.len() as u64) << 8) + ((ix.data.len() as u64) << 20)); } x };
    let parse = |i: usize| wincode::deserialize::<VersionedTransaction>(&txs[i]).unwrap();
    o.run("tx_parse", "solana-transaction", nt, |i| shape(&parse(i)), |i| wincode::serialize(&parse(i)).unwrap());

    let owned: Vec<VersionedTransaction> = (0..nt).map(parse).collect();
    o.run("tx_write", "solana-transaction", nt, |i| fold(&wincode::serialize(&owned[i]).unwrap()), |i| wincode::serialize(&owned[i]).unwrap());

    // turn real transactions back into instructions, then number the accounts again
    let jobs: Vec<(Address, Vec<Instruction>, solana_hash::Hash)> = owned.iter().filter(|t| t.message.address_table_lookups().is_none_or(|l| l.is_empty())).map(|t| {
        let m = &t.message; let k = m.static_account_keys(); let h = m.header(); let (rs, ns, nu) = (h.num_required_signatures as usize, h.num_readonly_signed_accounts as usize, h.num_readonly_unsigned_accounts as usize);
        let ixs = m.instructions().iter().map(|ix| Instruction { program_id: k[ix.program_id_index as usize], data: ix.data.clone(), accounts: ix.accounts.iter().map(|&a| { let a = a as usize;
            AccountMeta { pubkey: k[a], is_signer: a < rs, is_writable: if a < rs { a < rs - ns } else { a < k.len() - nu } } }).collect() }).collect();
        (k[0], ixs, m.recent_blockhash().clone()) }).collect();
    let jobs: Vec<_> = jobs.into_iter().filter(|j| !j.1.is_empty()).collect();
    let build = |i: usize| { let j = &jobs[i]; v0::Message::try_compile(&j.0, &j.1, &[], j.2.clone()).unwrap() };
    o.run("msg_build", "solana-message", jobs.len(), |i| { let m = build(i); (m.account_keys.len() + m.instructions.len() + m.header.num_readonly_unsigned_accounts as usize) as u64 ^ m.instructions.last().map_or(0, |x| x.accounts.iter().map(|&b| b as u64).sum()) },
        |i| VersionedMessage::V0(build(i)).serialize());
}
