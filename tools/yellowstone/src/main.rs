//! A pretend Yellowstone server for tests, with the messages of the project's own crate. It serves the
//! transactions that `tools/yellowstone_check.py` prepares, a slot at a time, and drops its callers.
use serde_json::Value;
use std::{collections::HashMap, pin::Pin, sync::{atomic::{AtomicU64, Ordering::SeqCst}, Arc}, time::Duration};
use tokio_stream::{wrappers::ReceiverStream, Stream, StreamExt};
use tonic::{Request, Response, Status, Streaming};
use yellowstone_grpc_proto::{geyser::{geyser_server::{Geyser, GeyserServer}, subscribe_update::UpdateOneof, *}, solana::storage::confirmed_block as cb};

/// The slot at which the first caller comes. The server was there before, so its oldest slot is from before.
const FIRST: u64 = 1_000;
fn hex_of(v: &Value) -> Vec<u8> { hex::decode(v.as_str().unwrap()).unwrap() }
fn list(v: &Value) -> impl Iterator<Item = &Value> { v.as_array().unwrap().iter() }
fn num(v: &Value) -> u64 { v.as_u64().unwrap() }

/// One prepared transaction, and the addresses in it.
struct Tx { info: SubscribeUpdateTransactionInfo, keys: Vec<String>, failed: bool, owners: Vec<String>, changed: Vec<String> }

/// The owners of the token accounts, and of those that hold another amount after it or are closed, as
/// `plugin/filter/filter.rs` of the project finds them.
fn owners(meta: &cb::TransactionStatusMeta) -> (Vec<String>, Vec<String>) {
    let (before, after) = (&meta.pre_token_balances, &meta.post_token_balances);
    let amount = |list: &[cb::TokenBalance], b: &cb::TokenBalance| list.iter().find(|x| x.account_index == b.account_index).and_then(|x| x.ui_token_amount.as_ref().map(|a| a.amount.clone()));
    let all: Vec<_> = before.iter().chain(after).filter(|b| !b.owner.is_empty()).collect();
    let changed = all.iter().filter(|b| amount(before, b) != amount(after, b)).map(|b| b.owner.clone()).collect();
    (all.iter().map(|b| b.owner.clone()).collect(), changed)
}

fn read(v: &Value) -> Tx {
    let (m, r) = (&v["message"], &v["meta"]);
    let ix = |x: &Value| (num(&x[0]) as u32, hex_of(&x[1]), hex_of(&x[2]));
    let balance = |b: &Value| cb::TokenBalance { account_index: num(&b[0]) as u32, mint: b[1].as_str().unwrap().into(), owner: b[2].as_str().unwrap_or("").into(), program_id: String::new(),
        ui_token_amount: Some(cb::UiTokenAmount { ui_amount: 0.0, decimals: num(&b[4]) as u32, amount: b[3].as_str().unwrap().into(), ui_amount_string: String::new() }) };
    let mut inner: Vec<cb::InnerInstructions> = vec![];
    for g in list(&r["inner"]) {
        inner.push(cb::InnerInstructions { index: num(&g[0]) as u32, instructions: list(&g[1]).map(|x| { let (program_id_index, accounts, data) = ix(x); cb::InnerInstruction { program_id_index, accounts, data, stack_height: x[3].as_u64().map(|n| n as u32) } }).collect() });
    }
    let config = m["config"].as_array().map(|c| cb::TransactionConfig { priority_fee: c[0].as_u64(), compute_unit_limit: c[1].as_u64().map(|n| n as u32), loaded_accounts_data_size_limit: c[2].as_u64().map(|n| n as u32), heap_size: c[3].as_u64().map(|n| n as u32) });
    let message = cb::Message {
        header: Some(cb::MessageHeader { num_required_signatures: num(&m["header"][0]) as u32, num_readonly_signed_accounts: num(&m["header"][1]) as u32, num_readonly_unsigned_accounts: num(&m["header"][2]) as u32 }),
        account_keys: list(&m["keys"]).map(hex_of).collect(), recent_blockhash: hex_of(&m["blockhash"]),
        instructions: list(&m["instructions"]).map(|x| { let (program_id_index, accounts, data) = ix(x); cb::CompiledInstruction { program_id_index, accounts, data } }).collect(),
        versioned: m["versioned"].as_bool().unwrap(), config,
        address_table_lookups: list(&m["lookups"]).map(|l| cb::MessageAddressTableLookup { account_key: hex_of(&l[0]), writable_indexes: hex_of(&l[1]), readonly_indexes: hex_of(&l[2]) }).collect(),
    };
    let failed = r["failed"].as_bool().unwrap();
    let meta = cb::TransactionStatusMeta {
        err: failed.then(|| cb::TransactionError { err: vec![1] }), fee: num(&r["fee"]), pre_balances: list(&r["pre"]).map(num).collect(), post_balances: list(&r["post"]).map(num).collect(),
        inner_instructions: inner, log_messages: list(&r["logs"]).map(|l| l.as_str().unwrap().into()).collect(),
        pre_token_balances: list(&r["tokens_before"]).map(balance).collect(), post_token_balances: list(&r["tokens_after"]).map(balance).collect(),
        loaded_writable_addresses: list(&r["writable"]).map(hex_of).collect(), loaded_readonly_addresses: list(&r["readonly"]).map(hex_of).collect(), ..Default::default()
    };
    let (owners, changed) = owners(&meta);
    let signatures: Vec<Vec<u8>> = list(&v["signatures"]).map(hex_of).collect();
    Tx { info: SubscribeUpdateTransactionInfo { signature: signatures[0].clone(), is_vote: false, transaction: Some(cb::Transaction { signatures, message: Some(message) }), meta: Some(meta), index: 0 },
         keys: list(&v["all_keys"]).map(|k| k.as_str().unwrap().to_string()).collect(), failed, owners, changed }
}

struct Fake { failing: Arc<AtomicU64>, turns: AtomicU64, slots: Arc<HashMap<u64, Vec<Tx>>>, now: Arc<AtomicU64>, window: u64, calls: Arc<AtomicU64>, pings: Arc<AtomicU64>, token: String, calm: u64, mode: String }

fn fits(f: &SubscribeRequestFilterTransactions, t: &Tx) -> bool {
    let more: &[String] = match f.token_accounts { None => &[], Some(0) => &t.owners, Some(_) => &t.changed };
    let has = |k: &String| t.keys.contains(k) || more.contains(k);
    (f.account_include.is_empty() || f.account_include.iter().any(has)) && f.account_required.iter().all(has) && !f.account_exclude.iter().any(has) && f.failed.map_or(true, |x| x == t.failed)
}

fn unbase58(text: &str) -> Vec<u8> {
    let mut out = vec![0u8; 32];
    for c in text.bytes() {
        let mut carry = b"123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".iter().position(|&x| x == c).unwrap() as u32;
        for b in out.iter_mut().rev() { carry += *b as u32 * 58; *b = carry as u8; carry >>= 8; }
    }
    out
}

impl Fake { fn oldest(&self, now: u64) -> u64 { now.saturating_sub(self.window).max(1) } }

type Out = Pin<Box<dyn Stream<Item = Result<SubscribeUpdate, Status>> + Send>>;

#[tonic::async_trait]
impl Geyser for Fake {
    type SubscribeStream = Out;
    async fn subscribe(&self, q: Request<Streaming<SubscribeRequest>>) -> Result<Response<Out>, Status> {
        if q.metadata().get("x-token").and_then(|t| t.to_str().ok()) != Some(&self.token) { return Err(Status::unauthenticated("no such token")); }
        let mut input = q.into_inner();
        let ask = input.next().await.ok_or(Status::invalid_argument("nothing asked"))??;
        let call = self.calls.fetch_add(1, SeqCst); let now = self.now.load(SeqCst);
        let from_drop = self.failing.load(SeqCst);
        println!("call {call} from_slot {:?} at {now} commitment {:?} slots {:?} transactions {:?} accounts {:?}", ask.from_slot, ask.commitment, ask.slots, ask.transactions, ask.accounts);
        // a few refusals after each drop, for what the server's own trouble is and not the caller's request
        if from_drop > 0 {
            self.failing.fetch_sub(1, SeqCst); println!("refused call {call}");
            return Err(if self.mode == "honest-late" { Status::unavailable("restarting") } else if from_drop % 2 == 1 { Status::internal("something broke") } else { Status::unknown("something broke") });
        }
        // the way from the caller to here takes a while, and time goes on. Not for the first call, which would
        // then begin after slots that the check takes for told.
        if self.mode == "honest-late" && ask.from_slot.is_some() { tokio::time::sleep(Duration::from_millis(50)).await; }
        let now = self.now.load(SeqCst); let oldest = self.oldest(now); let turn = self.turns.fetch_add(1, SeqCst);
        // a server from before from_slot does not know it, and starts from now
        let from = if self.mode != "old" { ask.from_slot } else { None };
        if let Some(s) = from { if s < oldest { println!("refused {s}, the oldest is {oldest}"); return Ok(Response::new(Box::pin(tokio_stream::iter([Err(Status::out_of_range(format!("broadcast from {s} is not available, last available: {oldest}")))])))); } }
        let (tx, rx) = tokio::sync::mpsc::channel(64);
        let (slots, clock, pings) = (self.slots.clone(), self.now.clone(), self.pings.clone());
        tokio::spawn(async move { while let Some(Ok(m)) = input.next().await { if m.ping.is_some() { pings.fetch_add(1, SeqCst); } } });
        // how long this one lasts, and how it ends
        let life = if turn >= self.calm { u64::MAX } else { 50 + turn * 13 % 40 };
        // going silent costs the caller half a minute, so the best server does it once
        let end = if self.mode == "honest-pings" { 4 } else if turn + 1 == self.calm && self.mode == "honest" && self.window >= 100_000 { 3 } else { turn % 3 };
        let (failing, faults) = (self.failing.clone(), match self.mode.as_str() { "honest-shaky" | "honest-late" => 2, _ => 0 });
        tokio::spawn(async move {
            let update = |filters: Vec<String>, u| Ok(SubscribeUpdate { filters, update_oneof: Some(u), created_at: None });
            let mut at = from.unwrap_or(now + 1); let mut sent = 0u64;
            loop {
                while clock.load(SeqCst) < at { tokio::time::sleep(Duration::from_millis(2)).await; }
                let empty = vec![]; let list = slots.get(&at).unwrap_or(&empty);
                // some of a slot comes after the word that it is done
                for part in 0..3 {
                    if part == 1 {
                        let names = ask.slots.keys().cloned().collect::<Vec<_>>();
                        if at % 11 != 0 && tx.send(update(names, UpdateOneof::Slot(SubscribeUpdateSlot { slot: at, parent: Some(at - 1), status: 1, ..Default::default() }))).await.is_err() { return; }
                        // each account that is asked for by name changes in every slot
                        for (name, f) in &ask.accounts { for a in &f.account {
                            let info = SubscribeUpdateAccountInfo { pubkey: unbase58(a), lamports: at * 2, owner: vec![6; 32], executable: false, rent_epoch: u64::MAX, data: at.to_le_bytes().to_vec(), write_version: at * 10 + call * 1_000_000, txn_signature: Some(vec![3; 64]) };
                            if tx.send(update(vec![name.clone()], UpdateOneof::Account(SubscribeUpdateAccount { account: Some(info), slot: at, is_startup: false, ..Default::default() }))).await.is_err() { return; }
                        } }
                        continue;
                    }
                    for (i, t) in list.iter().enumerate().filter(|(i, _)| (i % 2 == 0) == (part == 0)) {
                        let names: Vec<String> = ask.transactions.iter().filter(|(_, f)| fits(f, t)).map(|(n, _)| n.clone()).collect();
                        if names.is_empty() { continue; }
                        let mut info = t.info.clone(); info.index = i as u64;
                        if tx.send(update(names, UpdateOneof::Transaction(SubscribeUpdateTransaction { transaction: Some(info), slot: at, ..Default::default() }))).await.is_err() { return; }
                        sent += 1;
                    }
                }
                if at % 10 == 0 && tx.send(update(vec![], UpdateOneof::Ping(SubscribeUpdatePing {}))).await.is_err() { return; }
                at += 1;
                if sent + (at - from.unwrap_or(now + 1)) >= life {
                    println!("call {call} ends at {at} in way {end}"); failing.store(faults, SeqCst);
                    match end { 0 => { let _ = tx.send(Err(Status::unavailable("restarting"))).await; } 1 => {} 2 => { let _ = tx.send(Err(Status::internal("lagged"))).await; }
                        // still there, but its slots stand still
                        4 => { while tx.send(update(vec![], UpdateOneof::Ping(SubscribeUpdatePing {}))).await.is_ok() { tokio::time::sleep(Duration::from_secs(1)).await; } }
                        _ => { tokio::time::sleep(Duration::from_secs(3600)).await; } }
                    return;
                }
            }
        });
        Ok(Response::new(Box::pin(ReceiverStream::new(rx))))
    }
    async fn subscribe_replay_info(&self, _: Request<SubscribeReplayInfoRequest>) -> Result<Response<SubscribeReplayInfoResponse>, Status> {
        println!("asked for the oldest slot");
        Ok(Response::new(SubscribeReplayInfoResponse { first_available: Some(self.oldest(self.now.load(SeqCst))) }))
    }
    type SubscribeDeshredStream = Pin<Box<dyn Stream<Item = Result<SubscribeUpdateDeshred, Status>> + Send>>;
    async fn subscribe_deshred(&self, _: Request<Streaming<SubscribeDeshredRequest>>) -> Result<Response<Self::SubscribeDeshredStream>, Status> { Err(Status::unimplemented("")) }
    type SubscribeGossipStream = Pin<Box<dyn Stream<Item = Result<SubscribeUpdateGossip, Status>> + Send>>;
    async fn subscribe_gossip(&self, _: Request<SubscribeGossipRequest>) -> Result<Response<Self::SubscribeGossipStream>, Status> { Err(Status::unimplemented("")) }
    async fn ping(&self, q: Request<PingRequest>) -> Result<Response<PongResponse>, Status> { Ok(Response::new(PongResponse { count: q.into_inner().count })) }
    async fn get_latest_blockhash(&self, _: Request<GetLatestBlockhashRequest>) -> Result<Response<GetLatestBlockhashResponse>, Status> { Err(Status::unimplemented("")) }
    async fn get_block_height(&self, _: Request<GetBlockHeightRequest>) -> Result<Response<GetBlockHeightResponse>, Status> { Err(Status::unimplemented("")) }
    async fn get_slot(&self, _: Request<GetSlotRequest>) -> Result<Response<GetSlotResponse>, Status> { Err(Status::unimplemented("")) }
    async fn is_blockhash_valid(&self, _: Request<IsBlockhashValidRequest>) -> Result<Response<IsBlockhashValidResponse>, Status> { Err(Status::unimplemented("")) }
    async fn get_version(&self, _: Request<GetVersionRequest>) -> Result<Response<GetVersionResponse>, Status> { Err(Status::unimplemented("")) }
}

/// yellowstone-fake PORT TRANSACTIONS TOKEN WINDOW DROPS SLOT_MS MODE
///
/// `honest` goes silent at its last drop, and the other modes do not. `honest-loud` has nothing else to it.
/// `honest-shaky` has two short faults after each drop, `honest-late` is away for longer after one
/// and slow to answer, and `honest-pings` drops nobody but sends only pings. `old` does not know how to
/// start from a slot. With port 0 it takes a free one. Either way it prints which.
#[tokio::main]
async fn main() {
    let a: Vec<String> = std::env::args().collect(); let n = |i: usize| a[i].parse::<u64>().unwrap();
    let mut slots: HashMap<u64, Vec<Tx>> = HashMap::new();
    for line in std::fs::read_to_string(&a[2]).unwrap().lines() { let v: Value = serde_json::from_str(line).unwrap(); slots.entry(num(&v["slot"])).or_default().push(read(&v)); }
    let (now, pings, calls) = (Arc::new(AtomicU64::new(FIRST)), Arc::new(AtomicU64::new(0)), Arc::new(AtomicU64::new(0)));
    let fake = Fake { slots: Arc::new(slots), now: now.clone(), window: n(4), calls: calls.clone(), pings: pings.clone(), token: a[3].clone(), calm: n(5), mode: a[7].clone(), failing: Arc::new(AtomicU64::new(0)), turns: AtomicU64::new(0) };
    let step = n(6);
    // time stands still until the first caller is there
    tokio::spawn(async move { loop { tokio::time::sleep(Duration::from_millis(step)).await; if calls.load(SeqCst) > 0 { let s = now.fetch_add(1, SeqCst); if s % 50 == 0 { println!("slot {s}, {} pings from callers", pings.load(SeqCst)); } } } });
    let incoming = tonic::transport::server::TcpIncoming::bind(format!("127.0.0.1:{}", a[1]).parse().unwrap()).unwrap().with_nodelay(Some(true));
    println!("port {}", incoming.local_addr().unwrap().port());
    tonic::transport::Server::builder().add_service(GeyserServer::new(fake)).serve_with_incoming(incoming).await.unwrap();
}
