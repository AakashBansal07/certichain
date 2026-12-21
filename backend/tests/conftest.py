"""Integration fixtures. They need a local Hardhat node with the contract deployed:
   npm run node   (terminal 1)  and  npm run deploy:local  (terminal 2)."""
import dataclasses
import io
import os
import sys
import uuid
from pathlib import Path

import bcrypt
import pytest
from eth_account import Account
from web3 import Web3

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app                  # noqa: E402
from config import load_config              # noqa: E402
from services.chain import ChainService     # noqa: E402
from services.db import Database           # noqa: E402
from services.ipfs import IPFSService       # noqa: E402

os.environ.setdefault("JWT_SECRET", "test-jwt-secret-test-jwt-secret")
os.environ.setdefault("KEY_ENCRYPTION_SECRET", "test-encryption-secret")


def make_pdf(label=None) -> bytes:
    """A tiny but valid-looking PDF; a unique label gives it a unique hash."""
    label = label or uuid.uuid4().hex
    return f"%PDF-1.4\n1 0 obj<<>>endobj\n% {label}\ntrailer<<>>\n%%EOF\n".encode()


def _send(w3, admin, tx):
    signed = admin.sign_transaction(tx)
    raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(raw), timeout=60)


@pytest.fixture(scope="session")
def base_cfg():
    os.environ["IPFS_MODE"] = "mock"
    return load_config()


@pytest.fixture(scope="session")
def chain(base_cfg):
    svc = ChainService(base_cfg)
    if not svc.w3.is_connected():
        pytest.skip("No local chain. Start one with `npm run node` and deploy first.")
    return svc


@pytest.fixture
def ctx(base_cfg, chain, tmp_path):
    cfg = dataclasses.replace(base_cfg, db_path=str(tmp_path / "t.db"), rate_limit_enabled=False,
                              max_upload_mb=1, ipfs_mode="mock")
    db = Database(cfg.db_path, cfg.key_encryption_secret)
    ipfs = IPFSService(cfg, mock_dir=tmp_path / "ipfs")
    app = create_app(cfg, chain=chain, ipfs=ipfs, db=db)
    return app, cfg, chain, db


def new_university(cfg, chain, db, whitelist=True, name="Test University"):
    w3 = chain.w3
    admin = Account.from_key(os.environ["DEPLOYER_PRIVATE_KEY"])
    wallet = Account.create()
    if whitelist:
        tx = chain.contract.functions.addUniversity(wallet.address).build_transaction(
            {"from": admin.address, "chainId": cfg.chain_id,
             "nonce": w3.eth.get_transaction_count(admin.address, "pending")})
        _send(w3, admin, tx)
    _send(w3, admin, {"from": admin.address, "to": wallet.address, "value": Web3.to_wei(1, "ether"),
                      "nonce": w3.eth.get_transaction_count(admin.address, "pending"),
                      "chainId": cfg.chain_id, "gas": 21000, "gasPrice": w3.eth.gas_price})
    email = f"{uuid.uuid4().hex[:8]}@uni.test"
    db.create_university(name, email, bcrypt.hashpw(b"password123", bcrypt.gensalt()).decode(),
                         wallet.address, wallet.key.hex())
    return email


@pytest.fixture
def client(ctx):
    return ctx[0].test_client()


@pytest.fixture
def uni_token(ctx, client):
    _, cfg, chain, db = ctx
    email = new_university(cfg, chain, db)
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    return r.get_json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def issue(client, token, pdf: bytes, **over):
    data = {"studentName": "Asha Verma", "degree": "B.Tech Computer Science",
            "graduationYear": "2025", "file": (io.BytesIO(pdf), "cert.pdf")}
    data.update(over)
    return client.post("/api/v1/issue", data=data, headers=auth(token),
                       content_type="multipart/form-data")


def verify(client, pdf: bytes, name="cert.pdf"):
    return client.post("/api/v1/verify", data={"file": (io.BytesIO(pdf), name)},
                       content_type="multipart/form-data")
