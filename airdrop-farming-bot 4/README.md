# Airdrop Farming Bot (EN)

Playbook-driven EVM automation (swap / batch NFT mint / approve+stake / bridge / Stargate) with dry-run and anti-sybil strategies.

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env
python run.py run --plan playbooks/sepolia_swap_eth_to_usdc.yaml --dry-run
```
