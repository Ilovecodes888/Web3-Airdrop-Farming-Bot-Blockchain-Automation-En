import os, json, time
from dataclasses import dataclass
from typing import Optional, Literal
from web3 import Web3
from ..core.task import BaseTask, TaskContext
from ..utils.tx_helper import fill_defaults, sign_and_send_with_retry
from ..utils.strategy import get_profile, choose_gas
Mode = Literal["taxi","bus"]
@dataclass
class _SgCfg:
    stargate_contract: str
    dst_eid: int
    amount_units: float
    receiver: Optional[str] = None
    mode: Mode = "taxi"
    src_token: Optional[str] = None
    wait_receipt: bool = True
    rate_limit_sec: int = 2
class StargateV2Send(BaseTask):
    kind = "stargate_v2_send"
    def _abi(self, name: str):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", name)
        with open(path, "r") as f: return json.load(f)
    def run(self, ctx: TaskContext):
        w3 = ctx.w3; acct = ctx.wallet.account; chain_id = ctx.network.get("chain_id")
        c = _SgCfg(**self.cfg)
        sg = w3.eth.contract(address=Web3.to_checksum_address(c.stargate_contract), abi=self._abi("stargate_v2_token.abi.json"))
        try: token_addr = sg.functions.token().call()
        except Exception: token_addr = c.src_token or "0x0000000000000000000000000000000000000000"
        decimals = 18
        if token_addr != "0x0000000000000000000000000000000000000000":
            erc20 = w3.eth.contract(address=Web3.to_checksum_address(c.src_token or token_addr), abi=[
                {"inputs":[],"name":"decimals","outputs":[{"internalType":"uint8","name":"","type":"uint8"}],"stateMutability":"view","type":"function"},
                {"inputs":[{"internalType":"address","name":"spender","type":"address"},{"internalType":"uint256","name":"amount","type":"uint256"}],"name":"approve","outputs":[{"internalType":"bool","name":"","type":"bool"}],"stateMutability":"nonpayable","type":"function"},
                {"inputs":[{"internalType":"address","name":"owner","type":"address"},{"internalType":"address","name":"spender","type":"address"}],"name":"allowance","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],"stateMutability":"view","type":"function"}])
            decimals = erc20.functions.decimals().call()
        amount = int(float(c.amount_units) * (10 ** decimals))
        to = Web3.to_bytes(hexstr=(c.receiver or acct.address)).rjust(32, b"\x00")[-32:]
        oftCmd = b"" if c.mode == "taxi" else bytes(1)
        sendParam = (c.dst_eid, to, amount, amount, b"", b"", oftCmd)
        try: fee = sg.functions.quoteSend(sendParam).call()[0]
        except Exception as e: self._record(ctx,"error",{"reason":f"quoteSend_failed:{e}"}); return
        prof = get_profile(ctx.network.get("strategy","balanced")); max_fee, prio = choose_gas(w3, prof)
        if token_addr != "0x0000000000000000000000000000000000000000":
            allowance = erc20.functions.allowance(acct.address, Web3.to_checksum_address(c.stargate_contract)).call()
            if allowance < amount:
                tx = erc20.functions.approve(Web3.to_checksum_address(c.stargate_contract), amount).build_transaction({"from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
                tx = fill_defaults(w3, tx, chain_id, acct.address)
                if not ctx.dry_run:
                    h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=c.wait_receipt); self._record(ctx,"ok",{"action":"approve","tx_hash":h,"amount":amount})
                    if c.rate_limit_sec: time.sleep(c.rate_limit_sec)
        tx = sg.functions.sendToken(sendParam, (fee, 0), acct.address).build_transaction({"from": acct.address, "value": fee + (amount if token_addr == "0x0000000000000000000000000000000000000000" else 0), "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
        tx = fill_defaults(w3, tx, chain_id, acct.address)
        if ctx.dry_run: self._record(ctx,"ok",{"action":"stargate_send_dryrun","dst_eid": c.dst_eid,"amount": amount,"fee": fee}); return
        h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=c.wait_receipt); self._record(ctx,"ok",{"action":"stargate_send","tx_hash":h,"fee":fee,"amount":amount})
        if c.rate_limit_sec: time.sleep(c.rate_limit_sec)
