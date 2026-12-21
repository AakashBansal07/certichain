"""Environment loading. Fails fast with a clear message if something required is missing."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


class ConfigError(RuntimeError):
    pass


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable: {name} (see .env.example)")
    return value


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    rpc_url: str
    chain_id: int
    jwt_secret: str
    key_encryption_secret: str
    frontend_origin: str
    max_upload_mb: int
    public_student_name: bool
    ipfs_mode: str            # "pinata" or "mock"
    pinata_jwt: str
    ipfs_gateway: str
    explorer_tx_url: str      # e.g. https://sepolia.etherscan.io/tx/ ; empty on local chains
    db_path: str
    contract_address: str
    rate_limit_enabled: bool

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def load_config() -> Config:
    ipfs_mode = os.getenv("IPFS_MODE", "pinata").strip().lower()
    if ipfs_mode not in {"pinata", "mock"}:
        raise ConfigError("IPFS_MODE must be 'pinata' or 'mock'")

    deployment = ROOT / "backend" / "contract" / "deployment.json"
    contract_address = os.getenv("CONTRACT_ADDRESS", "").strip()
    chain_id = os.getenv("CHAIN_ID", "").strip()
    if deployment.exists():
        import json
        info = json.loads(deployment.read_text())
        contract_address = contract_address or info["address"]
        chain_id = chain_id or str(info["chainId"])
    if not contract_address:
        raise ConfigError("No contract address. Run the deploy script first (npm run deploy:local).")

    return Config(
        rpc_url=os.getenv("RPC_URL", "http://127.0.0.1:8545").strip(),
        chain_id=int(chain_id or 31337),
        jwt_secret=_required("JWT_SECRET"),
        key_encryption_secret=_required("KEY_ENCRYPTION_SECRET"),
        frontend_origin=os.getenv("FRONTEND_ORIGIN", "http://localhost:5000").strip(),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "10")),
        public_student_name=_flag("PUBLIC_STUDENT_NAME"),
        ipfs_mode=ipfs_mode,
        pinata_jwt=_required("PINATA_JWT") if ipfs_mode == "pinata" else "",
        ipfs_gateway=os.getenv("IPFS_GATEWAY", "https://gateway.pinata.cloud/ipfs/").strip(),
        explorer_tx_url=os.getenv("EXPLORER_TX_URL", "").strip(),
        db_path=os.getenv("DB_PATH", str(ROOT / "backend" / "data" / "certichain.db")),
        contract_address=contract_address,
        rate_limit_enabled=_flag("RATE_LIMIT_ENABLED", "true"),
    )
