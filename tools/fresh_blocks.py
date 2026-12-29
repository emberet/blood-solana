"""Looks through a few new mainnet blocks for things at the supported venues that this library does not know.

    blood build examples.trades.main -o /tmp/trades
    python3 tools/fresh_blocks.py /tmp/trades                         # 3 new blocks, one request a second
    python3 tools/fresh_blocks.py /tmp/trades --blocks 10
    python3 tools/fresh_blocks.py /tmp/trades --saved SLOT.json ...   # saved replies to getBlock, no network
    python3 tools/fresh_blocks.py /tmp/trades --planted               # whether it finds what is planted

It reports three things. An instruction that is in none of the venues' published interfaces. A record of a
trade or a coin whose length is not the published one, so that the venue may state something new in it. And
an instruction where a wallet's token left and another came, from which the library reads no trade, or a
wrong one, by `trade_check.py`. Any of them can be harmless: it says where to look. It ends with 1 if it
found something, with 0 if not, and with 2 if it read no block. Needs `pip install solders`.

The names and layouts below are from 29 December 2026: pump-fun/pump-public-docs e244b35,
raydium-io/raydium-idl e7e0c96, raydium-amm 4287e6f and raydium-clmm 7eb1844, orca-so/whirlpools 044d082,
MeteoraAg's dlmm-sdk da1ce97, dlmm-pro-sdk ce0caf1, damm-v2-sdk 38d953a, damm-v1-sdk c4ec8ff and
dynamic-bonding-curve-sdk ac72f07, all on GitHub, and the interfaces that Jupiter and PumpSwap
keep on chain. When one of them has something new, add it here after the library
reads it.
"""
import base64, collections, hashlib, json, os, re, sys, tempfile, time
import trade_check as check, trade_data

tag = lambda kind, name: bytes.fromhex(name[2:]) if name.startswith("0x") else hashlib.sha256(f"{kind}:{name}".encode()).digest()[:8]
SELF_CALL = bytes.fromhex("e445a52e51cb9a1d")  # in front of a record that a program sends to itself
IDL_CALL = bytes.fromhex("40f4bc78a7e9690a")  # every Anchor program has this one, for its interface

CALLS = {
    "pump.fun": """add_quote_control_mint add_quote_mint admin_cto admin_set_idl_authority admin_update_token_incentives buy buy_exact_quote_in_v2 buy_exact_quote_in_v3
        buy_exact_sol_in buy_v2 buy_v3 claim_cashback claim_cashback_v2 claim_token_incentives close_user_volume_accumulator collect_creator_fee
        collect_creator_fee_v2 create create_v2 distribute_creator_fees distribute_creator_fees_v2 distribute_fee_to_holders extend_account
        get_minimum_distributable_fee init_user_volume_accumulator initialize initialize_quote_control migrate migrate_bonding_curve_creator
        migrate_v2 multi_hop_curve_swap remove_quote_control_mint remove_quote_mint sell sell_v2 sell_v3 set_block0_tax_bps set_creator
        set_max_curve_depth set_mayhem_virtual_params set_metaplex_creator set_params set_quote_control_admin set_quote_control_mint_reserves
        set_quote_control_reserves_admin set_reserved_fee_recipients set_virtual_quote_reserves sweep_creator_fee sweep_protocol_fee
        sync_user_volume_accumulator toggle_cashback_enabled toggle_create_v2 toggle_mayhem_mode update_buyback_config update_creator_fee_config
        update_global_authority update_holder_reward_config""",
    "PumpSwap": """admin_cto_pool admin_set_coin_creator admin_update_token_incentives boost_buy_and_burn buy buy_exact_quote_in buy_exact_quote_in_v2 buy_v2 claim_cashback
        claim_token_incentives close_user_volume_accumulator collect_coin_creator_fee create_config create_pool deposit disable extend_account
        init_boost init_user_volume_accumulator migrate_pool_coin_creator multi_hop_swap sell sell_v2 set_boost_authority set_coin_creator
        set_reserved_fee_recipients sweep_creator_fee sweep_protocol_fee sync_user_volume_accumulator toggle_boost toggle_cashback_enabled
        toggle_mayhem_mode transfer_creator_fees_to_pump transfer_creator_fees_to_pump_v2 update_admin update_buyback_config update_creator_fee_config
        update_fee_config withdraw""",
    "Raydium CPMM": """close_permission_pda collect_creator_fee collect_fund_fee collect_protocol_fee create_amm_config create_permission_pda deposit initialize
        initialize_with_permission swap_base_input swap_base_output update_amm_config update_pool_status withdraw""",
    "Raydium CLMM": """close_limit_order close_position close_protocol_position collect_fund_fee collect_protocol_fee collect_remaining_rewards create_amm_config
        create_customizable_pool create_dynamic_fee_config create_operation_account create_pool create_support_mint_associated decrease_limit_order
        decrease_liquidity decrease_liquidity_v2 increase_limit_order increase_liquidity increase_liquidity_v2 initialize_reward open_limit_order
        open_position open_position_v2 open_position_with_token22_nft set_reward_params settle_limit_order swap swap_router_base_in swap_v2
        transfer_reward_owner update_amm_config update_dynamic_fee_config update_operation_account update_pool_status update_reward_infos""",
    "Raydium LaunchLab": """buy_exact_in buy_exact_out claim_creator_fee claim_platform_fee claim_platform_fee_from_vault claim_vested_token close_platform_global_access
        collect_fee collect_migrate_fee create_config create_platform_config create_platform_global_access create_platform_vesting_account
        create_vesting_account initialize initialize_v2 initialize_with_token_2022 migrate_to_amm migrate_to_cpswap remove_platform_curve_param
        sell_exact_in sell_exact_out update_config update_platform_config update_platform_curve_param""",
    "Jupiter": """claim claim_token close_token withdraw_token_account_excess_lamports 0x5368c096b4479cc6 create_token_ledger create_token_account
        close_wsol_token_account exact_out_route route route_with_token_ledger set_token_ledger shared_accounts_exact_out_route shared_accounts_route
        shared_accounts_route_with_token_ledger exact_out_route_v2 route_v2 shared_accounts_exact_out_route_v2 shared_accounts_route_v2
        route_with_attestation shared_accounts_route_with_attestation""",
    "Orca Whirlpool": """initialize_config initialize_pool initialize_tick_array initialize_dynamic_tick_array initialize_fee_tier initialize_reward set_reward_emissions
        open_position open_position_with_metadata increase_liquidity decrease_liquidity update_fees_and_rewards collect_fees collect_reward
        collect_protocol_fees swap close_position set_default_fee_rate set_default_protocol_fee_rate set_fee_rate set_protocol_fee_rate
        set_fee_authority set_collect_protocol_fees_authority set_reward_authority set_reward_authority_by_super_authority
        set_reward_emissions_super_authority two_hop_swap initialize_position_bundle initialize_position_bundle_with_metadata delete_position_bundle
        open_bundled_position close_bundled_position open_position_with_token_extensions close_position_with_token_extensions lock_position
        reset_position_range transfer_locked_position initialize_adaptive_fee_tier set_default_base_fee_rate set_delegated_fee_authority
        set_initialize_pool_authority set_preset_adaptive_fee_constants initialize_pool_with_adaptive_fee set_fee_rate_by_delegated_fee_authority
        set_adaptive_fee_constants set_config_feature_flag collect_fees_v2 collect_protocol_fees_v2 collect_reward_v2 decrease_liquidity_v2
        increase_liquidity_v2 increase_liquidity_by_token_amounts_v2 initialize_pool_v2 initialize_reward_v2 set_reward_emissions_v2 swap_v2
        two_hop_swap_v2 reposition_liquidity_v2 initialize_config_extension set_config_extension_authority set_token_badge_authority
        initialize_token_badge delete_token_badge set_token_badge_attribute idl_include""",
    "Meteora DLMM": """add_liquidity add_liquidity2 add_liquidity_by_strategy add_liquidity_by_strategy2 add_liquidity_by_strategy_one_side add_liquidity_by_weight
        add_liquidity_by_weight2 add_liquidity_one_side add_liquidity_one_side_precise add_liquidity_one_side_precise2 cancel_limit_order claim_fee
        claim_fee2 claim_protocol_fee2 claim_reward claim_reward2 close_claim_fee_operator_account close_limit_order_if_empty close_operator_account
        close_position close_position2 close_position_if_empty close_preset_parameter close_preset_parameter2 close_token_badge
        create_operator_account decrease_position_length for_idl_type_generation_do_not_call fund_reward go_to_a_bin increase_oracle_length
        increase_position_length increase_position_length2 initialize_bin_array initialize_bin_array_bitmap_extension
        initialize_customizable_permissionless_lb_pair initialize_customizable_permissionless_lb_pair2 initialize_lb_pair initialize_lb_pair2
        initialize_permission_lb_pair initialize_position initialize_position2 initialize_position_by_operator initialize_position_pda
        initialize_preset_parameter initialize_reward initialize_token_badge patch_bin_array_bitmap_extension place_limit_order rebalance_liquidity
        remove_all_liquidity remove_liquidity remove_liquidity2 remove_liquidity_by_range remove_liquidity_by_range2 set_activation_point
        set_pair_status set_pair_status_permissionless set_permissionless_operation_bits set_pre_activation_duration set_pre_activation_swap_address
        swap swap2 swap_exact_out swap_exact_out2 swap_with_price_impact swap_with_price_impact2 update_base_fee_parameters
        update_dynamic_fee_parameters update_fees_and_reward2 update_fees_and_rewards update_position_operator update_reward_duration
        update_reward_funder withdraw_ineligible_reward""",
    "Meteora DLMM Pro": """add_liquidity add_liquidity_by_weight add_liquidity_imbalance cancel_limit_order claim_fee claim_partner_fee claim_protocol_fee2 claim_reward
        close_config close_limit_order close_operator_account close_position create_dynamic_config create_operator_account create_static_config
        expand_position for_idl_type_generation_do_not_call increase_oracle_length initialize_circuit_breaker initialize_launch_pool
        initialize_pool_with_dynamic_config initialize_pool_with_static_config initialize_reward initialize_tick_array
        initialize_tick_bitmap_extension lock_permanent_position lock_vesting_position open_limit_order open_position refresh_fees_and_rewards
        remove_liquidity remove_liquidity_by_bps remove_position set_circuit_breaker set_pool_status set_reward_emission swap swap_partial_fill
        update_limit_order_delegate_permission update_partner_fee update_position_delegate_permission update_reward_authority
        withdraw_ineligible_rewards""",
    "Meteora DAMM v2": """add_liquidity claim_position_fee claim_protocol_fee2 claim_reward close_config close_operator_account close_position close_token_badge create_config
        create_dynamic_config create_operator_account create_position create_token_badge dummy_ix fix_pool_fee_params fund_reward
        initialize_customizable_pool initialize_pool initialize_pool_with_dynamic_config initialize_reward lock_inner_position lock_position
        permanent_lock_position refresh_vesting remove_all_liquidity remove_liquidity set_pool_status split_position split_position2 swap swap2
        update_delegate_permission update_pool_fees update_reward_duration update_reward_funder withdraw_dead_liquidity_reward
        withdraw_ineligible_reward zero_pool_rate_limiter""",
    "Meteora DAMM v1": """add_balance_liquidity add_imbalance_liquidity bootstrap_liquidity claim_fee claim_protocol_fee2 close_config close_operator_account create_config
        create_lock_escrow create_mint_metadata create_operator_account enable_or_disable_pool get_pool_info
        initialize_customizable_permissionless_constant_product_pool initialize_permissioned_pool
        initialize_permissionless_constant_product_pool_with_config initialize_permissionless_constant_product_pool_with_config2
        initialize_permissionless_pool initialize_permissionless_pool_with_fee_tier lock override_curve_param partner_claim_fee
        remove_balance_liquidity remove_liquidity_single_side set_pool_fees set_whitelisted_vault swap update_activation_point withdraw_protocol_fees
        zap_protocol_fee""",
    "Meteora DBC": """claim_creator_trading_fee claim_creator_trading_fee2 claim_partner_pool_creation_fee claim_protocol_fee2 claim_protocol_pool_creation_fee
        claim_trading_fee claim_trading_fee2 close_claim_protocol_fee_operator close_operator_account close_token_badge create_config create_config2
        create_config_with_transfer_hook create_locker create_operator_account create_partner_metadata create_token_badge create_virtual_pool_metadata
        creator_withdraw_surplus initialize_virtual_pool_with_spl_token initialize_virtual_pool_with_token2022
        initialize_virtual_pool_with_token2022_transfer_hook migrate_meteora_damm migrate_meteora_damm_claim_lp_token
        migrate_meteora_damm_lock_lp_token migration_damm_v2 migration_damm_v2_create_metadata migration_meteora_damm_create_metadata
        partner_withdraw_surplus swap swap2 swap2_with_transfer_hook transfer_pool_creator withdraw_leftover withdraw_migration_fee""",
}
KNOWN = {v: {tag("global", n) for n in names.split()} | {IDL_CALL} for v, names in CALLS.items()}
AMM_CALLS = range(19)  # AMM v4 uses the first byte instead

# How long each part of a record is, after its tag. `s` is text and `v34` a list of parts of 34 bytes, both with
# their length in front. `z8` is a part that the venue has not published and that was 0 in every record so
# far, so another value is reported.
DAMM_V2 = "32 1 1 1 17 80 8 8 8 8 8 8"; DBC_2 = "32 32 1 1 17 72 8 8 8"; DBC_3 = "32 32 1 1 1 1 8 8 8 8 8 8 8 16 8 8"
RECORDS = {
    "pump.fun": {"TradeEvent": "32 8 8 1 32 8 8 8 8 8 32 8 8 32 8 8 1 8 8 8 8 s 1 8 8 8 8 v34 32 8 8 8 8 8 8 8 8", "CompletePumpAmmMigrationEvent": "32 32 8 8 8 32 8 32 32",
                 "CreateEvent": "s s s 32 32 32 32 8 8 8 8 8 32 1 1 32 8 8 1 1", "PostCompleteBuyEvent": "32 32 32 32 8 8 8 8 8 8 8 8 8 8 8 8 8"},
    "PumpSwap": {"BuyEvent": "112 224 8 8 1 8 8 8 8 8 s 8 8 8 8 16 1 8 8 8 8 z8", "SellEvent": "112 224 8 8 8 8 8 8 16 1 8 8 8 8 z8", "CreatePoolEvent": "8 2 32 32 32 1 1 56 1 32 32 32 32 32 1 8 1 1"},
    "Raydium CPMM": {"SwapEvent": "32 48 1 32 32 8 8 1"},
    "Raydium CLMM": {"SwapEvent": "128 32 1 16 16 4 8 8"},  # the last two are not in the published interface yet
    "Raydium LaunchLab": {"TradeEvent": "32 104 1 1 1"},
    "Jupiter": {"SwapEvent": "32 32 8 32 8", "SwapsEvent": "v112", "FeeEvent": "32 32 8"},
    "Orca Whirlpool": {"Traded": "32 1 16 16 8 8 8 8 8 8"},
    "Meteora DLMM": {"Swap": "32 32 4 4 8 8 1 8 8 16 8", "Swap2Evt": "32 32 4 4 1 16 56 1 1", "Swap3Evt": "32 32 4 4 1 16 72 1 1"},
    "Meteora DLMM Pro": {"EvtSwap": "32 4 4 16 16 1 80 1 1"}, "Meteora DAMM v2": {"EvtSwap2": DAMM_V2}, "Meteora DAMM v1": {"Swap": "40"},
    "Meteora DBC": {"EvtSwap": "32 32 1 1 16 56 8 8", "EvtSwap2": DBC_2, "EvtSwap3": DBC_3, "EvtSwap2WithTransferHook": DBC_2, "EvtSwap3WithTransferHook": DBC_3},
}
LAYOUTS = {v: {tag("event", n): (n, parts.split()) for n, parts in all.items()} for v, all in RECORDS.items()}
RAY_LOG = {0: 75, 1: 113, 2: 97, 3: 57, 4: 57}  # AMM v4's records, by their first byte, and their whole length

def left_over(data, parts):
    """How many bytes follow the last part. Below 0 if the record ends before it. `None` if a part that was
    always 0 is not."""
    at = 0
    for p in parts:
        if p[0] == "z":
            if any(data[at:at + int(p[1:])]): return None
            p = p[1:]
        if p[0] in "sv": at += 4 + int.from_bytes(data[at:at + 4], "little") * (1 if p == "s" else int(p[1:]))
        else: at += int(p)
    return len(data) - at

def unknown_calls(replay):
    for _, program, _, data in replay.steps:
        venue = check.VENUES.get(program)
        if not venue or data[:8] == SELF_CALL: continue
        if venue == "Raydium AMM v4":
            if not data or data[0] not in AMM_CALLS: yield venue, data[:1].hex()
        elif data[:8] not in KNOWN[venue]: yield venue, data[:8].hex()

def records(replay, logs):
    """The venue and the bytes of each record, from self-calls and from the logs of the program that ran."""
    for _, program, _, data in replay.steps:
        if program in check.VENUES and data[:8] == SELF_CALL: yield check.VENUES[program], data[8:]
    running = []
    for line in logs or []:
        w = line.split(" ")
        if line.startswith("Program ") and len(w) == 4 and w[2] == "invoke": running.append(w[1])
        elif line.startswith("Program ") and len(w) >= 3 and running and w[1] == running[-1] and w[2].rstrip(":") in ("success", "failed"): running.pop()
        elif running and running[-1] in check.VENUES and line.startswith(("Program data: ", "Program log: ray_log: ")):
            try: yield check.VENUES[running[-1]], base64.b64decode(w[-1], validate=True)
            except ValueError: pass  # another line that only starts the same

def odd_records(replay, logs):
    for venue, data in records(replay, logs):
        if venue == "Raydium AMM v4":
            if data and data[0] in RAY_LOG and len(data) != RAY_LOG[data[0]]: yield venue, f"ray_log {data[0]}", len(data) - RAY_LOG[data[0]]
        elif data[:8] in LAYOUTS[venue]:
            name, parts = LAYOUTS[venue][data[:8]]; extra = left_over(data[8:], parts)
            if extra != 0: yield venue, name, extra

def is_refund(replay, wrong):
    """Whether plain SOL that came with a sale is the deposit of an account that was closed beside it. pump.fun
    pays both without an instruction that says so, and `trade_check.py` counts it as a part of the sale."""
    m = re.fullmatch(r"\w+ got (\d+) lamports, not (\d+)", wrong)
    closed = sum(-n for k, n in replay.direct.items() if n < 0 and replay.lamports_after.get(k) == 0)
    return bool(m) and closed > 0 and int(m[1]) - int(m[2]) == closed

class Report:
    def __init__(self): self.found, self.example, self.seen, self.odd = collections.Counter(), {}, collections.Counter(), 0
    def add(self, what, signature): self.found[what] += 1; self.example.setdefault(what, signature)

    def look(self, program, results):
        """Looks through replies in the form that `getTransaction` gives."""
        replays = []
        for r in results:
            self.seen["transactions"] += 1
            try: replays.append((check.Replay(r), r))
            except BaseException as e:  # solders can panic, which is not an Exception
                if isinstance(e, KeyboardInterrupt): raise
                self.add("a transaction that this tool cannot read", f"number {self.seen['transactions']} of all that it saw, {type(e).__name__}: {str(e)[:80]}")
        ours = [(x, r) for x, r in replays if not x.failed and any(p in check.VENUES for _, p, _, _ in x.steps)]
        self.seen["with a venue in them"] += len(ours)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "replies.jsonl")
            open(path, "w").write("".join(json.dumps(trade_data.trim({"result": r})) + "\n" for _, r in ours))
            trades = check.read_trades(program, [path])
        for x, r in ours:
            for venue, data in unknown_calls(x): self.add(f"{venue}: an instruction that is not published, {data or 'without data'}", x.signature)
            for venue, name, extra in odd_records(x, r["meta"].get("logMessages")): self.add(f"{venue}: {name} " + ("has a value in a part that is not published" if extra is None else f"is {abs(extra)} bytes {'longer' if extra > 0 else 'shorter'} than published"), x.signature)
            wrong, _ = check.check(x, trades[x.signature]); self.seen["trades read"] += len(trades[x.signature])
            for _, venue, data in x.missed: self.add(f"{venue}: no trade read where tokens were exchanged, {data}", x.signature)
            for w in wrong:
                if not is_refund(x, w): self.add("a trade or a replay that does not match the balances", f"{x.signature}: {w}")

    def show(self):
        print(", ".join(f"{n} {k}" for k, n in self.seen.items()))
        for what, n in self.found.most_common(): print(f"  {n:5} {what}\n        {self.example[what]}")
        if not self.found: print("nothing new")

def whole(slot, block):
    """A block's transactions as `getTransaction` gives them."""
    return [{"slot": slot, "transaction": t["transaction"], "meta": t["meta"]} for t in block["transactions"]]

def new_blocks(count):
    ask = lambda slot: trade_data.rpc("getBlock", [slot, {"encoding": "base64", "transactionDetails": "full", "maxSupportedTransactionVersion": 255, "rewards": False, "commitment": "finalized"}])
    slot = trade_data.rpc("getSlot", [{"commitment": "finalized"}])["result"] - 20
    for _ in range(3 * count):
        if not count: return
        time.sleep(1); block = ask(slot).get("result")
        if block: print(f"block {slot}: {len(block['transactions'])} transactions", flush=True); count -= 1; yield slot, block
        slot -= 1

def base58(data):
    n, out = int.from_bytes(data, "big"), ""; letters = "".join(check.LETTERS)
    while n: n, k = divmod(n, 58); out = letters[k] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out

def planted(program):
    """Changes saved transactions, which have nothing new in them, and looks for each change."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../testdata/trades"); failed = 0
    def inner(program_id, change):
        """Changes the first instruction of this program that another one ran, or its first record."""
        def apply(r, keys):
            for g in r["meta"]["innerInstructions"] or []:
                for i in g["instructions"]:
                    data = check.unbase58(i["data"])
                    if keys[i["programIdIndex"]] == program_id and change(data) is not None: i["data"] = base58(change(data)); return True
        return apply
    def logged(r, keys):
        for n, line in enumerate(r["meta"]["logMessages"] or []):
            if line.startswith("Program data: ") and base64.b64decode(line[14:])[:8] == tag("event", "Traded"):
                r["meta"]["logMessages"][n] = "Program data: " + base64.b64encode(base64.b64decode(line[14:]) + bytes(8)).decode(); return True
    ids = {v: k for k, v in check.VENUES.items()}
    new_call = lambda d: None if d[:8] == SELF_CALL else b"\x99" * 8 + d[8:]
    new_field = lambda d: d + bytes(8) if d[:8] == SELF_CALL and d[8:16] in LAYOUTS["PumpSwap"] else None
    cases = [("an unknown instruction", "pump_swap", inner(ids["PumpSwap"], new_call), "PumpSwap: an instruction that is not published, 9999999999999999"),
             ("a longer record in a self-call", "pump_swap", inner(ids["PumpSwap"], new_field), "Event is 8 bytes longer than published"),
             ("a longer record in the logs", "orca_whirlpool", logged, "Orca Whirlpool: Traded is 8 bytes longer than published"),
             ("a value where there was always 0", "pump_swap", inner(ids["PumpSwap"], lambda d: d[:-1] + b"\1" if d[:8] == SELF_CALL and d[8:16] in LAYOUTS["PumpSwap"] else None), "Event has a value in a part that is not published"),
             ("a swap that the library does not read", "pump_swap", inner(ids["PumpSwap"], new_call), "PumpSwap: no trade read where tokens were exchanged, 9999999999999999")]
    for name, file, change, want in cases:
        for line in open(f"{folder}/{file}.jsonl"):
            r = json.loads(line)["result"]; before = Report(); before.look(program, [r])
            if before.found or not change(r, check.Replay(r).keys): continue
            after = Report(); after.look(program, [r]); ok = any(k.endswith(want) for k in after.found)
            print(f"{'found' if ok else 'NOT FOUND'}: {name}"); failed += not ok; break
        else: print(f"NOT PLANTED: {name}"); failed += 1
    return failed

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0].startswith("-"): raise SystemExit(__doc__)
    if args[1:] == ["--planted"]: sys.exit(1 if planted(args[0]) else 0)
    report, blocks = Report(), 0
    if args[1:2] == ["--saved"]: source = ((int(os.path.basename(p).split(".")[0]), json.load(open(p))["result"]) for p in args[2:])
    else: source = new_blocks(int(args[2]) if args[1:2] == ["--blocks"] else 3)
    for slot, block in source: report.look(args[0], whole(slot, block)); blocks += 1
    if not blocks: print("no block could be read"); sys.exit(2)
    report.show(); sys.exit(1 if report.found else 0)
