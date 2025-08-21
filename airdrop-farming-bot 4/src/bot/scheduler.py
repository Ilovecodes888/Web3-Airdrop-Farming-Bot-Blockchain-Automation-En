import csv, random, time
from typing import Dict, Any, List
from .core.rpc import get_w3
from .core.wallet import Wallet
from .core.task import TaskContext
from .tasks.swap_uniswap_v2 import SwapUniswapV2
from .tasks.mint_erc721 import MintERC721
from .tasks.stake_erc20 import StakeERC20
from .tasks.bridge_op_stack import BridgeOpStack
from .tasks.stargate_v2_send import StargateV2Send
from .utils.strategy import get_profile, pick_jitter_range
_TASKS = {
    "swap_uniswap_v2": SwapUniswapV2,
    "mint_erc721": MintERC721,
    "stake_erc20": StakeERC20,
    "bridge_op_stack": BridgeOpStack,
    "stargate_v2_send": StargateV2Send,
}
class Scheduler:
    def __init__(self, env: Dict[str, Any], plan: Dict[str, Any], dry_run: bool, report_path: str):
        self.env = env; self.plan = plan; self.dry_run = dry_run; self.report_path = report_path
        self.rows: List[Dict[str, Any]] = []
    def execute(self):
        net = self.plan.get("network", {})
        w3 = get_w3(net.get("rpc_url") or self.env.get("RPC_URL"))
        chain_id = net.get("chain_id") or self.env.get("CHAIN_ID")
        wallets = self.plan.get("wallets") or [self.env.get("PRIVATE_KEY")]
        wallets = [w for w in wallets if w and w != "${PRIVATE_KEY}"]
        random.shuffle(wallets)
        strat = self.plan.get("strategy", "balanced")
        profile = get_profile(strat)
        jitter = self.plan.get("jitter") or {"min_seconds": profile["jitter"][0], "max_seconds": profile["jitter"][1]}
        for pk in wallets:
            w = Wallet(pk)
            for t in self.plan.get("tasks", []):
                ctx = TaskContext(w3=w3, wallet=w, network={"chain_id": chain_id, "strategy": strat, "jitter": jitter}, dry_run=self.dry_run, report=self.rows)
                cls = _TASKS.get(t.get("kind"))
                if not cls: continue
                cls(t).run(ctx)
                ms, mx = jitter["min_seconds"], jitter["max_seconds"]
                if mx > 0: time.sleep(random.uniform(ms, mx))
        if self.rows:
            keys = sorted(set().union(*[r.keys() for r in self.rows]))
            with open(self.report_path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(self.rows)
