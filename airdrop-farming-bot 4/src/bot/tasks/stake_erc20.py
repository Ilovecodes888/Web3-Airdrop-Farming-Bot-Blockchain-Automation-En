import json, os, time
from web3 import Web3
from ..core.task import BaseTask, TaskContext
from ..utils.tx_helper import fill_defaults, sign_and_send_with_retry
from ..utils.strategy import get_profile, choose_gas
class StakeERC20(BaseTask):
    kind = "stake_erc20"
    def run(self, ctx: TaskContext):
        w3 = ctx.w3; acct = ctx.wallet.account; chain_id = ctx.network.get("chain_id")
        staking = self.cfg.get("staking_contract"); token = self.cfg.get("token_address"); amount = int(self.cfg.get("amount_wei","0"))
        rate = int(self.cfg.get("rate_limit_sec","0")); wait = bool(self.cfg.get("wait_receipt", False))
        if not all([staking, token]) or amount <= 0: self._record(ctx,"error",{"reason":"missing token/staking/amount"}); return
        abi20_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "erc20_min_abi.json"); erc20_abi = json.load(open(abi20_path))
        abi_path = self.cfg.get("abi_path"); method = self.cfg.get("method_name","stake")
        staking_abi = json.load(open(abi_path)) if abi_path and os.path.exists(abi_path) else [{"inputs":[{"internalType":"uint256","name":"amount","type":"uint256"}],"name":"stake","outputs":[],"stateMutability":"nonpayable","type":"function"}]
        token_c = w3.eth.contract(address=Web3.to_checksum_address(token), abi=erc20_abi)
        staking_c = w3.eth.contract(address=Web3.to_checksum_address(staking), abi=staking_abi)
        profile = get_profile(ctx.network.get("strategy","balanced")); max_fee, prio = choose_gas(w3, profile)
        allowance = 0
        try: allowance = token_c.functions.allowance(acct.address, staking_c.address).call()
        except Exception: pass
        if allowance < amount:
            tx = token_c.functions.approve(staking_c.address, amount).build_transaction({"from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
            tx = fill_defaults(w3, tx, chain_id, acct.address)
            if ctx.dry_run: self._record(ctx,"ok",{"action":"approve_dryrun","spender": staking_c.address,"amount": amount})
            else:
                h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=wait); self._record(ctx,"ok",{"action":"approve","tx_hash":h}); 
                if rate>0: time.sleep(rate)
        tx = getattr(staking_c.functions, method)(amount).build_transaction({"from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
        tx = fill_defaults(w3, tx, chain_id, acct.address)
        if ctx.dry_run: self._record(ctx,"ok",{"action":"stake_dryrun","amount": amount}); return
        h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=wait); self._record(ctx,"ok",{"action":"stake","tx_hash":h,"amount": amount}); 
        if rate>0: time.sleep(rate)
