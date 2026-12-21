"""IPFS storage. 'pinata' mode talks to Pinata; 'mock' mode stores files locally so the
project runs end-to-end without an account (clearly marked as not decentralised)."""
import hashlib
import json
import logging
import time
from pathlib import Path

import requests

from utils.errors import ipfs_failure

log = logging.getLogger("certichain.ipfs")
PINATA = "https://api.pinata.cloud"
TIMEOUT = (30, 30)


class IPFSService:
    def __init__(self, cfg, mock_dir: Path | None = None):
        self.cfg = cfg
        self.mock = cfg.ipfs_mode == "mock"
        self.mock_dir = mock_dir or Path(cfg.db_path).parent / "mock_ipfs"
        if self.mock:
            self.mock_dir.mkdir(parents=True, exist_ok=True)

    # ── public API ──
    def _cipher(self):
        import base64
        from cryptography.fernet import Fernet
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("pdf-storage:" + self.cfg.key_encryption_secret).encode()).digest()))

    def pin_certificate(self, stream):
        import io
        stream.seek(0)
        encrypted = self._cipher().encrypt(stream.read())
        stream.seek(0)
        return self.pin_file(io.BytesIO(encrypted), "certificate.enc")

    def read_certificate(self, cid):
        if self.mock:
            path = self.read_mock(cid)
            if path is None:
                raise ipfs_failure("Certificate storage is unavailable.")
            raw = path.read_bytes()
        else:
            try:
                response = requests.get(self.gateway_url(cid), timeout=TIMEOUT)
                response.raise_for_status()
                raw = response.content
            except requests.RequestException:
                raise ipfs_failure("Certificate storage is unavailable.")
        # Legacy certificates were stored without encryption.
        return raw if raw.startswith(b"%PDF-") else self._cipher().decrypt(raw)

    def pin_file(self, stream, filename: str) -> str:
        if self.mock:
            stream.seek(0)
            data = stream.read()
            cid = "mockfile" + hashlib.sha256(data).hexdigest()[:40]
            (self.mock_dir / cid).write_bytes(data)
            return cid

        def send():
            stream.seek(0)
            return requests.post(
                f"{PINATA}/pinning/pinFileToIPFS",
                headers=self._auth(),
                files={"file": (filename, stream, "application/octet-stream")},
                timeout=TIMEOUT,
            )
        return self._with_retry(send)["IpfsHash"]

    def pin_json(self, obj: dict, name: str) -> str:
        if self.mock:
            raw = json.dumps(obj, sort_keys=True).encode()
            cid = "mockjson" + hashlib.sha256(raw).hexdigest()[:40]
            (self.mock_dir / cid).write_bytes(raw)
            return cid

        def send():
            return requests.post(
                f"{PINATA}/pinning/pinJSONToIPFS",
                headers=self._auth(),
                json={"pinataContent": obj, "pinataMetadata": {"name": name}},
                timeout=TIMEOUT,
            )
        return self._with_retry(send)["IpfsHash"]

    def unpin(self, cid: str) -> None:
        """Best-effort cleanup; never raises."""
        try:
            if self.mock:
                (self.mock_dir / cid).unlink(missing_ok=True)
            else:
                requests.delete(f"{PINATA}/pinning/unpin/{cid}", headers=self._auth(), timeout=TIMEOUT)
        except Exception:
            log.warning("Could not unpin %s: orphaned pin, remove it manually", cid)

    def gateway_url(self, cid: str) -> str:
        if self.mock:
            return f"/api/v1/ipfs/{cid}"
        return self.cfg.ipfs_gateway.rstrip("/") + "/" + cid

    def read_mock(self, cid: str):
        if not self.mock:
            return None
        path = (self.mock_dir / cid).resolve()
        if self.mock_dir.resolve() not in path.parents or not path.exists():
            return None
        return path

    # ── internals ──
    def _auth(self):
        return {"Authorization": f"Bearer {self.cfg.pinata_jwt}"}

    def _with_retry(self, send, attempts=3):
        """Retry 429/5xx and network errors with backoff. 4xx (except 429) fails at once."""
        for i in range(attempts):
            try:
                resp = send()
            except requests.RequestException as exc:
                log.warning("Pinata network error (attempt %d): %s", i + 1, exc)
                resp = None
            if resp is not None and resp.status_code == 200:
                return resp.json()
            if resp is not None:
                log.warning("Pinata HTTP %s: %s", resp.status_code, resp.text[:200])
                if resp.status_code != 429 and resp.status_code < 500:
                    break
            if i < attempts - 1:
                time.sleep(2 ** i * 0.5)
        raise ipfs_failure()
