import argparse
from .core.config import load_env_config, load_yaml
from .scheduler import Scheduler
def main(argv=None):
    p = argparse.ArgumentParser(prog="bot", description="Airdrop Farming Bot CLI")
    sub = p.add_subparsers(dest="cmd")
    run = sub.add_parser("run"); run.add_argument("--plan", required=True); run.add_argument("--dry-run", action="store_true"); run.add_argument("--report", default="run_report.csv")
    a = p.parse_args(argv)
    if a.cmd == "run":
        env = load_env_config(); plan = load_yaml(a.plan); Scheduler(env, plan, a.dry_run, a.report).execute()
    else:
        p.print_help()
