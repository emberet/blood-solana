//! What Token-2022's own code reads in mints and token accounts, for the tests of this library.
//!
//!     cargo run --release -- describe < BASE64_LINES   # one line for each, in the tests' own form
//!     cargo run --release -- rules < BASE64_LINES      # the same for what Mint.rules reads
//!     cargo run --release -- make 60                   # made-up ones, with every extension
//!     cargo run --release -- fees                      # rate, maximum, amount, fee and what arrives
//!     cargo run --release -- shown 1500                # factors, time, amount, decimals and what is shown
use base64::{Engine, engine::general_purpose::STANDARD};
use solana_address::Address;
use solana_nullable::MaybeNull;
use solana_program_option::COption;
use spl_token_2022_interface::extension::{
    BaseStateWithExtensions, BaseStateWithExtensionsMut, ExtensionType, StateWithExtensions, StateWithExtensionsMut,
    default_account_state::DefaultAccountState, immutable_owner::ImmutableOwner, metadata_pointer::MetadataPointer,
    interest_bearing_mint::InterestBearingConfig, mint_close_authority::MintCloseAuthority, non_transferable::{NonTransferable, NonTransferableAccount},
    pausable::PausableConfig, permanent_delegate::PermanentDelegate, transfer_fee::{TransferFee, TransferFeeAmount, TransferFeeConfig},
    scaled_ui_amount::ScaledUiAmountConfig, transfer_hook::{TransferHook, TransferHookAccount},
};
use spl_token_2022_interface::state::{Account, AccountState, Mint};
use spl_token_metadata_interface::state::TokenMetadata;
use std::io::BufRead;

fn key(k: &MaybeNull<Address>) -> String { Option::<Address>::from(*k).map_or("-".into(), |k| k.to_string()) }
fn hex(s: &str) -> String { s.bytes().map(|b| format!("{b:02x}")).collect() }
fn rate(f: &TransferFee) -> String { format!("{}/{}/{}", u64::from(f.epoch), u64::from(f.maximum_fee), u16::from(f.transfer_fee_basis_points)) }
fn others(all: Vec<ExtensionType>, read: &[ExtensionType]) -> String {
    all.into_iter().filter(|t| !read.contains(t)).map(|t| u16::from(t).to_string()).collect::<Vec<_>>().join(",")
}

fn describe(data: &[u8]) -> Option<String> {
    use ExtensionType as T;
    if let Ok(m) = StateWithExtensions::<Mint>::unpack(data) {
        let fee = m.get_extension::<TransferFeeConfig>().map_or("none".into(), |f| {
            format!("{},{},{},{},{}", key(&f.transfer_fee_config_authority), key(&f.withdraw_withheld_authority), u64::from(f.withheld_amount), rate(&f.older_transfer_fee), rate(&f.newer_transfer_fee))
        });
        let hook = m.get_extension::<TransferHook>().map_or("none".into(), |h| format!("{},{}", key(&h.authority), key(&h.program_id)));
        let delegate = m.get_extension::<PermanentDelegate>().map_or("-".into(), |d| key(&d.delegate));
        let frozen = m.get_extension::<DefaultAccountState>().is_ok_and(|s| s.state == AccountState::Frozen as u8);
        let pointer = m.get_extension::<MetadataPointer>().map_or("-".into(), |p| key(&p.metadata_address));
        let meta = m.get_variable_len_extension::<TokenMetadata>().map_or("none".into(), |t| {
            let extra: Vec<_> = t.additional_metadata.iter().map(|(k, v)| format!("{}:{}", hex(k), hex(v))).collect();
            format!("{},{},{},{},{},{}", key(&t.update_authority), t.mint, hex(&t.name), hex(&t.symbol), hex(&t.uri), extra.join("|"))
        });
        let other = others(m.get_extension_types().ok()?, &[T::TransferFeeConfig, T::TransferHook, T::PermanentDelegate, T::DefaultAccountState, T::NonTransferable, T::MetadataPointer, T::TokenMetadata]);
        return Some(format!("mint;fee={fee};hook={hook};delegate={delegate};frozen={frozen};fixed={};pointer={pointer};meta={meta};other={other}", m.get_extension::<NonTransferable>().is_ok()));
    }
    let a = StateWithExtensions::<Account>::unpack(data).ok()?;
    let withheld = a.get_extension::<TransferFeeAmount>().map_or("none".into(), |f| u64::from(f.withheld_amount).to_string());
    let other = others(a.get_extension_types().ok()?, &[T::TransferFeeAmount, T::NonTransferableAccount]);
    Some(format!("account;withheld={withheld};fixed={};other={other}", a.get_extension::<NonTransferableAccount>().is_ok()))
}

/// The part of a mint that `Mint.rules` reads. Factors are given as their 64 bits.
fn rules(data: &[u8]) -> Option<String> {
    let m = StateWithExtensions::<Mint>::unpack(data).ok()?;
    let close = m.get_extension::<MintCloseAuthority>().map_or("-".into(), |c| key(&c.close_authority));
    let pausing = m.get_extension::<PausableConfig>().map_or("none".into(), |p| format!("{},{}", key(&p.authority), bool::from(p.paused)));
    let scaled = m.get_extension::<ScaledUiAmountConfig>().map_or("none".into(), |s| {
        format!("{},{},{},{}", key(&s.authority), f64::from(s.multiplier).to_bits(), f64::from(s.new_multiplier).to_bits(), i64::from(s.new_multiplier_effective_timestamp))
    });
    Some(format!("decimals={};close={close};pausing={pausing};scaled={scaled};interest={}", m.base.decimals, m.get_extension::<InterestBearingConfig>().is_ok()))
}

/// The same made-up numbers every time.
struct Dice(u64);
impl Dice {
    fn next(&mut self) -> u64 { self.0 = self.0.wrapping_add(0x9e3779b97f4a7c15); let mut z = self.0; z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9); z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb); z ^ (z >> 31) }
    fn yes(&mut self) -> bool { self.next() % 2 == 0 }
    fn address(&mut self) -> Address { let mut b = [0u8; 32]; for c in b.chunks_mut(8) { c.copy_from_slice(&self.next().to_le_bytes()); } Address::from(b) }
    fn maybe(&mut self) -> MaybeNull<Address> { if self.next() % 4 == 0 { MaybeNull::default() } else { MaybeNull::try_from(Some(self.address())).unwrap() } }
    fn text(&mut self, most: u64) -> String { let n = self.next() % (most + 1); (0..n).map(|_| ['a', 'Z', '7', ' ', 'é', '猫', '🩸', '"'][(self.next() % 8) as usize]).collect() }
    fn fee(&mut self) -> TransferFee { TransferFee { epoch: (self.next() % 2000).into(), maximum_fee: self.next().into(), transfer_fee_basis_points: ((self.next() % 10_001) as u16).into() } }
}

fn make_mint(d: &mut Dice) -> Vec<u8> {
    use ExtensionType as T;
    let all = [T::TransferFeeConfig, T::MintCloseAuthority, T::DefaultAccountState, T::NonTransferable, T::PermanentDelegate, T::TransferHook, T::MetadataPointer, T::Pausable, T::ScaledUiAmount, T::InterestBearingConfig];
    let chosen: Vec<T> = all.into_iter().filter(|_| d.yes()).collect();
    let meta = d.yes().then(|| TokenMetadata { update_authority: d.maybe(), mint: d.address(), name: d.text(12), symbol: d.text(5), uri: d.text(60), additional_metadata: (0..d.next() % 4).map(|_| (d.text(8), d.text(20))).collect() });
    let mut size = ExtensionType::try_calculate_account_len::<Mint>(&chosen).unwrap();
    if let Some(m) = &meta { size = size.max(166) + m.tlv_size_of().unwrap() - 8; }
    // sometimes with empty room at the end, as an account has while it grows
    if !chosen.is_empty() || meta.is_some() { size += (d.next() % 3 * 40) as usize; }
    // a mint is never as long as a multisig account, which has no other mark
    if size == 355 { size += 2; }
    let mut data = vec![0u8; size];
    let mut s = StateWithExtensionsMut::<Mint>::unpack_uninitialized(&mut data).unwrap();
    for t in &chosen {
        match t {
            T::TransferFeeConfig => { let e = s.init_extension::<TransferFeeConfig>(true).unwrap(); e.transfer_fee_config_authority = d.maybe(); e.withdraw_withheld_authority = d.maybe(); e.withheld_amount = d.next().into(); e.older_transfer_fee = d.fee(); e.newer_transfer_fee = d.fee(); }
            T::MintCloseAuthority => s.init_extension::<MintCloseAuthority>(true).unwrap().close_authority = d.maybe(),
            T::DefaultAccountState => s.init_extension::<DefaultAccountState>(true).unwrap().state = 1 + (d.next() % 2) as u8,
            T::NonTransferable => { s.init_extension::<NonTransferable>(true).unwrap(); }
            T::PermanentDelegate => s.init_extension::<PermanentDelegate>(true).unwrap().delegate = d.maybe(),
            T::TransferHook => { let e = s.init_extension::<TransferHook>(true).unwrap(); e.authority = d.maybe(); e.program_id = d.maybe(); }
            T::MetadataPointer => { let e = s.init_extension::<MetadataPointer>(true).unwrap(); e.authority = d.maybe(); e.metadata_address = d.maybe(); }
            T::ScaledUiAmount => { let e = s.init_extension::<ScaledUiAmountConfig>(true).unwrap(); e.authority = d.maybe(); e.multiplier = f64::from_bits(d.next()).into(); e.new_multiplier = f64::from_bits(d.next()).into(); e.new_multiplier_effective_timestamp = (d.next() as i64).into(); }
            T::InterestBearingConfig => { s.init_extension::<InterestBearingConfig>(true).unwrap(); }
            _ => { let e = s.init_extension::<PausableConfig>(true).unwrap(); e.authority = d.maybe(); e.paused = d.yes().into(); }
        }
    }
    if let Some(m) = &meta { s.init_variable_len_extension(m, false).unwrap(); }
    s.base = Mint { mint_authority: COption::None, supply: d.next(), decimals: (d.next() % 10) as u8, is_initialized: true, freeze_authority: COption::Some(d.address()) };
    s.pack_base();
    s.init_account_type().unwrap();
    data
}

fn make_account(d: &mut Dice) -> Vec<u8> {
    use ExtensionType as T;
    let chosen: Vec<T> = [T::TransferFeeAmount, T::ImmutableOwner, T::NonTransferableAccount, T::TransferHookAccount].into_iter().filter(|_| d.yes()).collect();
    let mut data = vec![0u8; ExtensionType::try_calculate_account_len::<Account>(&chosen).unwrap()];
    let mut s = StateWithExtensionsMut::<Account>::unpack_uninitialized(&mut data).unwrap();
    for t in &chosen {
        match t {
            T::TransferFeeAmount => s.init_extension::<TransferFeeAmount>(true).unwrap().withheld_amount = d.next().into(),
            T::ImmutableOwner => { s.init_extension::<ImmutableOwner>(true).unwrap(); }
            T::NonTransferableAccount => { s.init_extension::<NonTransferableAccount>(true).unwrap(); }
            _ => { s.init_extension::<TransferHookAccount>(true).unwrap(); }
        }
    }
    s.base = Account { mint: d.address(), owner: d.address(), amount: d.next(), state: AccountState::Initialized, ..Account::default() };
    s.pack_base();
    s.init_account_type().unwrap();
    data
}

/// Older factor, newer factor, when it starts, the time, the raw amount and the decimals.
fn shown_cases(d: &mut Dice, random: u32) -> Vec<(f64, f64, i64, i64, u64, u8)> {
    let edges = [0.0, -0.0, 1.0, 10.0, 0.1, 0.99, 1.0038023030588032, 1.0 / 3.0, -1.0, -1e-300, f64::NAN, -f64::NAN, f64::INFINITY, f64::NEG_INFINITY,
        f64::MAX, f64::MIN_POSITIVE, 5e-324, f64::MIN_POSITIVE / 3.0, 1e-20, 1e19, 1e270, 1e289, 9.745314011399998e288, 1.0 + f64::EPSILON];
    let mut out = vec![];
    for f in edges { for a in [0, 1, 5, 101, 26_464_216, 1 << 53, (1 << 53) + 1, u64::MAX - 1, u64::MAX] { for p in [0, 2, 6, 8, 9, 18, 30, 255] { out.push((2.0, f, 0, 0, a, p)); } } }
    // which factor counts
    for (from, time) in [(0, -1), (0, 0), (1_763_337_300, 1_763_337_299), (1_763_337_300, 1_763_337_300), (i64::MIN, i64::MIN), (i64::MAX, i64::MAX), (i64::MAX, i64::MAX - 1), (-5, -6), (-5, -5)] {
        out.push((1.0, 10.0, from, time, 26_464_216, 8));
    }
    for i in 0..random {
        // like real ones, of any size, and any 64 bits at all
        let mut factor = || match i % 3 { 0 => 1.0 + (d.next() % 1_000_000) as f64 / 1e7, 1 => (d.next() % 1_000_000) as f64 * 10f64.powi((d.next() % 60) as i32 - 40), _ => f64::from_bits(d.next()) };
        let (older, newer) = (factor(), factor());
        let shift = d.next() % 64;
        let decimals = if i % 5 == 0 { d.next() % 256 } else { d.next() % 13 } as u8;
        out.push((older, newer, (d.next() % 3) as i64, 1, d.next() >> shift, decimals));
    }
    out
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut d = Dice(2022);
    match args.get(1).map(String::as_str) {
        Some("describe") => for line in std::io::stdin().lock().lines() {
            let line = line.unwrap(); println!("{line}\t{}", describe(&STANDARD.decode(&line).unwrap()).unwrap_or("refused".into()));
        },
        Some("make") => for i in 0..args[2].parse::<u64>().unwrap() { println!("{}", STANDARD.encode(if i % 4 == 3 { make_account(&mut d) } else { make_mint(&mut d) })); },
        Some("fees") => {
            let (rates, sizes) = ([0u16, 1, 25, 100, 999, 9_999, 10_000], [0u64, 1, 2, 99, 100, 101, 9_999, 10_000, 10_001, 1_000_000, u64::MAX / 10_000, u64::MAX - 1, u64::MAX]);
            let mut cases = vec![];
            for r in rates { for m in [0, 1, 5_000, u64::MAX] { for a in sizes { cases.push((r, m, a)); } } }
            for _ in 0..200 { let shift = d.next() % 64; cases.push(((d.next() % 10_001) as u16, d.next() >> (d.next() % 64), d.next() >> shift)); }
            for (r, m, a) in cases {
                let f = TransferFee { epoch: 0.into(), maximum_fee: m.into(), transfer_fee_basis_points: r.into() };
                println!("{r}\t{m}\t{a}\t{}\t{}", f.calculate_fee(a).unwrap(), f.calculate_post_fee_amount(a).unwrap());
            }
        }
        Some("rules") => for line in std::io::stdin().lock().lines() { println!("{}", rules(&STANDARD.decode(line.unwrap()).unwrap()).unwrap_or("refused".into())); },
        Some("shown") => for (older, newer, from, time, amount, decimals) in shown_cases(&mut d, args[2].parse().unwrap()) {
            let c = ScaledUiAmountConfig { multiplier: older.into(), new_multiplier: newer.into(), new_multiplier_effective_timestamp: from.into(), ..Default::default() };
            println!("{}\t{}\t{from}\t{time}\t{amount}\t{decimals}\t{}", older.to_bits(), newer.to_bits(), c.amount_to_ui_amount(amount, decimals, time).unwrap());
        },
        _ => eprintln!("usage: token2022 describe | rules | make COUNT | fees | shown COUNT"),
    }
}
