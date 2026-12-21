"""Public routes: verify by file or by hash, health, and (mock mode only) IPFS file serving."""
import datetime

from flask import Blueprint, current_app, jsonify, request, send_file

from extensions import limiter
from services.hashing import hash_pdf
from utils.errors import not_found
from utils.validators import clean_hash, require_file

bp = Blueprint("verify", __name__)


def _respond(doc_hash: str):
    svc = current_app.extensions["svc"]
    info = svc.chain.lookup(doc_hash)

    if not info["exists"]:
        return jsonify({"status": "not_found", "document_hash": doc_hash,
                        "message": "Document hash not found on blockchain."})

    with svc.db._conn() as c:
        c.execute("INSERT INTO verification_counts VALUES (?,1) ON CONFLICT(document_hash) DO UPDATE SET count=count+1", (doc_hash,))
    uni = svc.db.university_by_wallet(info["issuer"])
    tx_hash = svc.chain.issue_tx_hash(doc_hash, info["block_number"])
    iso = datetime.datetime.fromtimestamp(info["timestamp"], datetime.timezone.utc).isoformat(timespec="seconds")
    data = {
        "document_hash": doc_hash,
        "issuer": info["issuer"],
        "issuer_name": uni["name"] if uni else None,
        "timestamp": info["timestamp"],
        "timestamp_iso": iso,
        "block_number": info["block_number"],
        "ipfs_cid": info["ipfs_cid"],
        "ipfs_url": svc.ipfs.gateway_url(info["ipfs_cid"]),
        "tx_hash": tx_hash,
        "tx_url": (svc.cfg.explorer_tx_url + tx_hash) if (tx_hash and svc.cfg.explorer_tx_url) else None,
    }
    if info["is_valid"]:
        return jsonify({"status": "verified", "data": data})
    return jsonify({"status": "revoked", "data": data,
                    "message": "This certificate was revoked by the issuer."})


@bp.post("/verify")
@limiter.limit("30 per minute")
def verify_file():
    # Read-only: the upload is hashed from the request stream and never saved.
    upload = require_file(request)
    doc_hash, _ = hash_pdf(upload.stream)
    return _respond(doc_hash)


@bp.get("/verify/<doc_hash>")
@limiter.limit("60 per minute")
def verify_hash(doc_hash):
    return _respond(clean_hash(doc_hash))


@bp.get("/health")
def health():
    svc = current_app.extensions["svc"]
    body = svc.chain.health()
    body.update({"status": "ok", "ipfsMode": svc.cfg.ipfs_mode})
    return jsonify(body)


@bp.get("/ipfs/<cid>")
def mock_ipfs(cid):
    """Only exists in IPFS_MODE=mock, so the 'View on IPFS' link still works offline."""
    svc = current_app.extensions["svc"]
    path = svc.ipfs.read_mock(cid)
    if path is None or not cid.startswith("mockjson"):
        raise not_found()
    return send_file(path, mimetype="application/json" if cid.startswith("mockjson") else "application/pdf")
