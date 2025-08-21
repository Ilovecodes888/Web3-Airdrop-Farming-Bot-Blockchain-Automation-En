import json, os, time
from eth_utils import keccak
from eth_abi import encode as abi_encode
from web3 import Web3
from ..core.task import BaseTask, TaskContext
from ..utils.tx_helper import fill_defaults, sign_and_send_with_retry
from ..utils.strategy import get_profile, choose_gas
COMMON_SIGNATURES=[("mint()",[]),("mint(address)",["address"]),("safeMint(address)",["address"]),("publicMint(uint256)",["uint256"]),("mint(uint256)",["uint256"]),("claim()",[])]
def _enc_sig(sig): return keccak(text=sig)[:4]
def _enc_args(types, values): 
    if not types: return b""
    return abi_encode(types, values)
class MintERC721(BaseTask):
    kind = "mint_erc721"
    def run(self, ctx: TaskContext):
        w3 = ctx.w3; acct = ctx.wallet.account; chain_id = ctx.network.get("chain_id")
        addr = self.cfg.get("contract_address"); to_addr = self.cfg.get("to_address", acct.address); value_wei = int(self.cfg.get("value_wei","0"))
        rate = int(self.cfg.get("rate_limit_sec","0")); wait = bool(self.cfg.get("wait_receipt", False)); mode = self.cfg.get("mode","common")
        profile = get_profile(ctx.network.get("strategy","balanced")); max_fee, prio = choose_gas(w3, profile)
        if not addr: self._record(ctx,"error",{"reason":"contract_address missing"}); return
        if mode == "abi":
            abi_path = self.cfg.get("abi_path"); method = self.cfg.get("method_name","mint"); args = self.cfg.get("args",[])
            if not (abi_path and os.path.exists(abi_path)): self._record(ctx,"error",{"reason":"abi_path missing"}); return
            with open(abi_path,"r") as f: abi = json.load(f)
            c = w3.eth.contract(address=Web3.to_checksum_address(addr), abi=abi)
            tx = getattr(c.functions, method)(*args).build_transaction({"from": acct.address, "value": value_wei, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio})
            tx = fill_defaults(w3, tx, chain_id, acct.address)
            if ctx.dry_run: self._record(ctx,"ok",{"action":"mint_erc721_dryrun(abi)","to":addr}); return
            h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=wait); self._record(ctx,"ok",{"action":"mint_erc721(abi)","tx_hash":h}); 
            if rate>0: time.sleep(rate); return
        # common
        for sig, types in (self.cfg.get("common_signatures") or COMMON_SIGNATURES):
            try:
                data = _enc_sig(sig); vals = []
                for t in types:
                    if t=="address": vals.append(Web3.to_checksum_address(to_addr))
                    elif t=="uint256": vals.append(1)
                data += _enc_args(types, vals)
                tx = {"to": Web3.to_checksum_address(addr), "data": data, "value": value_wei, "from": acct.address, "maxFeePerGas": max_fee, "maxPriorityFeePerGas": prio}
                tx = fill_defaults(w3, tx, chain_id, acct.address)
                if ctx.dry_run: self._record(ctx,"ok",{"action":"mint_erc721_dryrun(common)","sig":sig}); return
                h = sign_and_send_with_retry(w3, acct, tx, wait_receipt=wait); self._record(ctx,"ok",{"action":"mint_erc721(common)","sig":sig,"tx_hash":h}); 
                if rate>0: time.sleep(rate); return
            except Exception: continue
        self._record(ctx,"error",{"reason":"all_common_signatures_failed"})
