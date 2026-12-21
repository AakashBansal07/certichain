#!/usr/bin/env python3
"""Create a demo university account and whitelist its wallet on-chain.

  python scripts/seed_university.py --name "Northfield Institute" --email registrar@northfield.edu --password demo1234

What it does:
  1. generates a fresh wallet for the university
  2. whitelists it on the contract using the SuperAdmin key (DEPLOYER_PRIVATE_KEY)
  3. on a local chain, sends it test ETH for gas (on Sepolia, fund the printed address from a faucet)
  4. saves the account (bcrypt password, AES/Fernet-encrypted wallet key) in the backend database
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import bcrypt                      # noqa: E402
from eth_account import Account    # noqa: E402
from web3 import Web3              # noqa: E402

from config import load_config     # noqa: E402
from services.chain import ChainService  # noqa: E402
from services.db import Database   # noqa: E402
import os                          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    args = ap.parse_args()
    if len(args.password) < 8:
        sys.exit("Use a password with at least 8 characters.")

    cfg = load_config()
    chain = ChainService(cfg)
    db = Database(cfg.db_path, cfg.key_encryption_secret)
    if db.university_by_email(args.email):
        sys.exit(f"{args.email} already exists.")

    admin_key = os.getenv("DEPLOYER_PRIVATE_KEY", "").strip()
    if not admin_key:
        sys.exit("Set DEPLOYER_PRIVATE_KEY (the SuperAdmin wallet) in .env")
    admin = Account.from_key(admin_key)
    w3 = chain.w3

    wallet = Account.create()
    print(f"New university wallet: {wallet.address}")

    # whitelist
    fn = chain.contract.functions.addUniversity(wallet.address)
    tx = fn.build_transaction({
        "from": admin.address, "chainId": cfg.chain_id,
        "nonce": w3.eth.get_transaction_count(admin.address, "pending"),
    })
    signed = admin.sign_transaction(tx)
    raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(raw), timeout=120)
    print("Whitelisted on-chain.")

    # fund (local chains only)
    if cfg.chain_id == 31337:
        tx = {"from": admin.address, "to": wallet.address, "value": Web3.to_wei(1, "ether"),
              "nonce": w3.eth.get_transaction_count(admin.address, "pending"),
              "chainId": cfg.chain_id, "gas": 21000, "gasPrice": w3.eth.gas_price}
        signed = admin.sign_transaction(tx)
        raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
        w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(raw), timeout=120)
        print("Funded with 1 test ETH.")
    else:
        print(f"Send some Sepolia ETH to {wallet.address} so it can pay gas.")

    pw_hash = bcrypt.hashpw(args.password.encode(), bcrypt.gensalt()).decode()
    db.create_university(args.name, args.email, pw_hash, wallet.address, wallet.key.hex())
    print(f"Account saved. Sign in at the University page with {args.email}")


if __name__ == "__main__":
    main()
