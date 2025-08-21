import os, json, time
from dataclasses import dataclass
from typing import Optional
from web3 import Web3
from ..core.task import BaseTask, TaskContext
from ..utils.tx_helper import fill_defaults, sign_and_send_with_retry
from ..utils.strategy import get_profile, choose_gas
@dataclass
class _BridgeCfg:
    bridge_address: str
    l2_gas: int = 200000
    recipient_l2: Optional[str] = None
    wait_receipt: bool = True
    rate_limit_sec: int = 2
    amount_eth_wei: Optional[int] = None
    l1_token: Optional[str] = None
    l2_token: Optional[str] = None
    amount_token_units: Optional[float] = None
class BridgeOpStack(BaseTask):
    kind = "bridge_op_stack"
    def _abi(self, name: str):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", name)
        with open(path, "r") as f: return json.load(f)
    def run(self, ctx: TaskContext):
        w3 = ctx.w3; acct = ctx.wallet.account; chain_id = ctx.network.get("chain_id")
        c = _BridgeCfg(**self.cfg)
        if not c.bridge_address: self._record(ctx,"error",{"reason":"bridge_address missing"}); return
        bridge = w3.eth.contract(address=Web3.to_checksum_address(c.bridge_address), abi=self._abi("opstack_L1StandardBridge.abi.json"))
        to = Web3.to_checksum_address(c.recipient_l2 or acct.address)
        profile = get_profile(ctx.network.get("strategy","balanced")); max_fee, prio = choose_gas(w3, profile)
        if c.amount_eth_wei is not None:
            tx = bridge.functions.depositETHTo(to, c.l2_gas, b"").build_transaction({"from": acct.address, "value": int(c.amount_eth_wei), "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
            tx = fill_defaults(w3, tx, chain_id, acct.address)
            if ctx.dry_run: self._record(ctx,"ok",{"action":"bridge_eth_dryrun","to":to,"value":c.amount_eth_wei}); return
            h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=c.wait_receipt); self._record(ctx,"ok",{"action":"bridge_eth","tx_hash":h}); 
            if c.rate_limit_sec: time.sleep(c.rate_limit_sec); return
        if not all([c.l1_token, c.l2_token, c.amount_token_units is not None]): self._record(ctx,"error",{"reason":"missing erc20 params"}); return
        erc20_abi=[{"inputs":[{"internalType":"address","name":"spender","type":"address"},{"internalType":"uint256","name":"amount","type":"uint256"}],"name":"approve","outputs":[{"internalType":"bool","name":"","type":"bool"}],"stateMutability":"nonpayable","type":"function"},
                   {"inputs":[{"internalType":"address","name":"owner","type":"address"},{"internalType":"address","name":"spender","type":"address"}],"name":"allowance","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],"stateMutability":"view","type":"function"},
                   {"inputs":[],"name":"decimals","outputs":[{"internalType":"uint8","name":"","type":"uint8"}],"stateMutability":"view","type":"function"}]
        token = w3.eth.contract(address=Web3.to_checksum_address(c.l1_token), abi=erc20_abi)
        decimals = token.functions.decimals().call(); amt = int(float(c.amount_token_units) * (10 ** decimals))
        allowance = token.functions.allowance(acct.address, Web3.to_checksum_address(c.bridge_address)).call()
        if allowance < amt:
            tx = token.functions.approve(Web3.to_checksum_address(c.bridge_address), amt).build_transaction({"from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
            tx = fill_defaults(w3, tx, chain_id, acct.address)
            if not ctx.dry_run:
                h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=c.wait_receipt); self._record(ctx,"ok",{"action":"approve","tx_hash":h,"amount":amt})
                if c.rate_limit_sec: time.sleep(c.rate_limit_sec)
        tx = bridge.functions.depositERC20To(Web3.to_checksum_address(c.l1_token), Web3.to_checksum_address(c.l2_token), to, amt, c.l2_gas, b"").build_transaction({"from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
        tx = fill_defaults(w3, tx, chain_id, acct.address)
        if ctx.dry_run: self._record(ctx,"ok",{"action":"bridge_erc20_dryrun","amount":amt}); return
        h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=c.wait_receipt); self._record(ctx,"ok",{"action":"bridge_erc20","tx_hash":h,"amount":amt})
        if c.rate_limit_sec: time.sleep(c.rate_limit_sec)
