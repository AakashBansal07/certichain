"""web3.py wrapper: reads for verification, signed transactions for issue/revoke."""
import json
import logging
import threading
from collections import defaultdict
from pathlib import Path

from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError

from utils.errors import ApiError, already_issued, chain_failure, forbidden, not_found

log = logging.getLogger("certichain.chain")
ABI_PATH = Path(__file__).resolve().parent.parent / "contract" / "CertiChain.json"
ZERO = "0x0000000000000000000000000000000000000000"


def _hex(h) -> str:
    """HexBytes/bytes -> 0x-prefixed string (web3 versions differ on the prefix)."""
    out = h.hex() if hasattr(h, "hex") else str(h)
    return out if out.startswith("0x") else "0x" + out


def _to_bytes32(hex_digest: str) -> bytes:
    return bytes.fromhex(hex_digest.removeprefix("0x"))


class ChainService:
    def __init__(self, cfg):
        self.cfg = cfg
        self.w3 = Web3(Web3.HTTPProvider(cfg.rpc_url, request_kwargs={"timeout": 30}))
        if self.w3.is_connected():
            if self.w3.eth.chain_id != cfg.chain_id:
                raise RuntimeError("RPC chain ID differs from CHAIN_ID; check .env.")
            if not self.w3.eth.get_code(Web3.to_checksum_address(cfg.contract_address)):
                raise RuntimeError("No contract at configured address; deploy first.")
        abi = json.loads(ABI_PATH.read_text())
        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(cfg.contract_address), abi=abi
        )
        # 4-byte selector -> custom error name, so reverts become friendly API errors
        self._errors = {}
        for item in abi:
            if item.get("type") == "error":
                sig = f"{item['name']}({','.join(i['type'] for i in item.get('inputs', []))})"
                self._errors["0x" + Web3.keccak(text=sig)[:4].hex().removeprefix("0x")] = item["name"]
        self._locks = defaultdict(threading.Lock)

    # ───────── reads ─────────
    def lookup(self, hash_hex: str) -> dict:
        is_valid, cid, ts, issuer, block = self.contract.functions.verifyCertificate(
            _to_bytes32(hash_hex)
        ).call()
        return {
            "exists": issuer != ZERO,
            "is_valid": bool(is_valid),
            "ipfs_cid": cid,
            "timestamp": int(ts),
            "issuer": issuer,
            "block_number": int(block),
        }

    def is_authorized(self, address: str) -> bool:
        return self.contract.functions.authorizedUniversities(Web3.to_checksum_address(address)).call()

    def issue_tx_hash(self, hash_hex: str, block_number: int):
        """Find the issuing transaction from the event log (cheap: one block)."""
        try:
            logs = self.contract.events.CertificateIssued().get_logs(
                from_block=block_number,
                to_block=block_number,
                argument_filters={"documentHash": _to_bytes32(hash_hex)},
            )
            return _hex(logs[0]["transactionHash"]) if logs else None
        except Exception:
            log.warning("Could not read issue event", exc_info=True)
            return None

    def health(self) -> dict:
        return {
            "connected": self.w3.is_connected(),
            "chainId": self.w3.eth.chain_id,
            "blockNumber": self.w3.eth.block_number,
            "contract": self.contract.address,
        }

    # ───────── writes ─────────
    def issue(self, private_key: str, hash_hex: str, cid: str) -> dict:
        fn = self.contract.functions.issueCertificate(_to_bytes32(hash_hex), cid)
        return self._send(private_key, fn)

    def revoke(self, private_key: str, hash_hex: str) -> dict:
        fn = self.contract.functions.revokeCertificate(_to_bytes32(hash_hex))
        return self._send(private_key, fn)

    def _send(self, private_key: str, fn) -> dict:
        account = Account.from_key(private_key)
        # One in-flight transaction per wallet so nonces can't collide.
        with self._locks[account.address]:
            try:
                w3 = self.w3
                params = {
                    "from": account.address,
                    "nonce": w3.eth.get_transaction_count(account.address, "pending"),
                    "chainId": self.cfg.chain_id,
                }
                params["gas"] = int(fn.estimate_gas({"from": account.address}) * 1.2)

                base_fee = w3.eth.get_block("latest").get("baseFeePerGas")
                if base_fee is not None:  # EIP-1559 network
                    tip = w3.eth.max_priority_fee
                    params["maxPriorityFeePerGas"] = tip
                    params["maxFeePerGas"] = base_fee * 2 + tip
                else:
                    params["gasPrice"] = w3.eth.gas_price

                signed = account.sign_transaction(fn.build_transaction(params))
                raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
                tx_hash = w3.eth.send_raw_transaction(raw)
                receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
            except (ContractCustomError, ContractLogicError) as exc:
                raise self._translate(exc)
            except ApiError:
                raise
            except Exception:
                log.exception("Transaction failed")
                raise chain_failure()

        if receipt["status"] != 1:
            raise chain_failure("The transaction was mined but reverted. Nothing was recorded.")
        return {
            "tx_hash": _hex(tx_hash),
            "block_number": receipt["blockNumber"],
        }

    def _translate(self, exc) -> ApiError:
        text = " ".join(str(a) for a in exc.args) + " " + str(getattr(exc, "data", ""))
        name = next((n for sel, n in self._errors.items() if sel in text), None)
        if name == "AlreadyIssued":
            return already_issued()
        if name == "NotAuthorizedUniversity":
            return forbidden()
        if name == "NotIssuer":
            return forbidden("Only the university that issued this certificate can revoke it.")
        if name == "NotFound":
            return not_found("That certificate is not on the registry.")
        if name == "AlreadyRevoked":
            return ApiError("ALREADY_REVOKED", "This certificate was already revoked.", 409)
        log.warning("Unmapped contract revert: %s", text)
        return chain_failure()
