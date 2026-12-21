"""University-only routes: issue, list own certificates, revoke."""
import datetime
import hashlib
import logging
import secrets

import jwt
from flask import Blueprint, current_app, g, jsonify, request

from extensions import limiter
from routes.auth import require_auth
from services.hashing import hash_pdf
from utils.errors import already_issued, forbidden, not_found
from utils.validators import clean_hash, clean_text, clean_year, require_file

bp = Blueprint("issue", __name__)
log = logging.getLogger("certichain.issue")


def _limit_key():
    """Rate-limit per signed-in wallet (verified token), falling back to the IP."""
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        try:
            cfg = current_app.extensions["svc"].cfg
            return "wallet:" + jwt.decode(header[7:], cfg.jwt_secret, algorithms=["HS256"])["sub"]
        except jwt.InvalidTokenError:
            pass
    return request.remote_addr


@bp.post("/issue")
@limiter.limit("10 per minute", key_func=_limit_key)
@require_auth
def issue_view():
    upload = require_file(request)
    result = issue_document(g.university, request.form, upload.stream)
    return jsonify(result), 201


def issue_document(uni, fields, stream):
    svc = current_app.extensions["svc"]
    wallet = uni["wallet_address"]
    if not svc.chain.is_authorized(wallet):
        raise forbidden()
    student = clean_text(fields.get("studentName"), "studentName")
    degree = clean_text(fields.get("degree"), "degree")
    year = clean_year(fields.get("graduationYear"))
    student_email = str(fields.get("studentEmail") or "").strip().lower()
    if student_email:
        from routes.portal import validate_email, student_exists
        validate_email(student_email)
        if not student_exists(student_email):
            from utils.errors import ApiError
            raise ApiError("STUDENT_UNKNOWN", "Student account must be created by admin first.", 400)

    # 3. Hash (this also checks the PDF magic bytes)
    doc_hash, _size = hash_pdf(stream)

    # 4. Duplicate pre-check, before spending on IPFS or gas
    if svc.chain.lookup(doc_hash)["exists"]:
        raise already_issued()

    # 5. Pin PDF, then build and pin metadata
    pinned = []
    try:
        pdf_cid = svc.ipfs.pin_certificate(stream)
        pinned.append(pdf_cid)

        salt = secrets.token_hex(16)
        metadata = {
            "schemaVersion": 1,
            "institution": uni["name"],
            "institutionAddress": wallet,
            "degree": degree,
            "graduationYear": year,
            "pdfCID": pdf_cid,
            "pdfEncrypted": True,
            "documentHash": doc_hash,
            "issuedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        }
        if svc.cfg.public_student_name:
            metadata["studentName"] = student
        else:  # private mode: the name itself never leaves the university
            metadata["studentNameHash"] = hashlib.sha256((student + salt).encode()).hexdigest()
        metadata_cid = svc.ipfs.pin_json(metadata, f"certichain-{doc_hash[:12]}")
        pinned.append(metadata_cid)

        # 6. Sign + send + wait. On failure, tidy the pins we just created.
        key = svc.db.decrypt_key(uni["encrypted_key"])
        result = svc.chain.issue(key, doc_hash, metadata_cid)
    except Exception:
        for cid in pinned:
            svc.ipfs.unpin(cid)
        raise

    svc.db.record_issue(
        document_hash=doc_hash, wallet_address=wallet, student_name=student, degree=degree,
        graduation_year=year, tx_hash=result["tx_hash"], metadata_cid=metadata_cid, pdf_cid=pdf_cid,
        student_email=student_email,
    )
    return {
        "status": "success",
        "tx_hash": result["tx_hash"],
        "tx_url": (svc.cfg.explorer_tx_url + result["tx_hash"]) if svc.cfg.explorer_tx_url else None,
        "document_hash": doc_hash,
        "metadata_cid": metadata_cid,
        "pdf_cid": pdf_cid,
        "block_number": result["block_number"],
        "student_salt": None if svc.cfg.public_student_name else salt,
    }


@bp.get("/certificates")
@require_auth
def list_certificates():
    svc = current_app.extensions["svc"]
    items = []
    for row in svc.db.issued_by(g.university["wallet_address"]):
        live = svc.chain.lookup(row["document_hash"])  # chain is the source of truth for status
        items.append({
            "document_hash": row["document_hash"],
            "student_name": row["student_name"],
            "degree": row["degree"],
            "graduation_year": row["graduation_year"],
            "issued_at": row["created_at"],
            "tx_hash": row["tx_hash"],
            "status": "valid" if live["is_valid"] else ("revoked" if live["exists"] else "not_found"),
        })
    return jsonify({"status": "success", "certificates": items})


@bp.post("/certificates/<doc_hash>/revoke")
@require_auth
def revoke(doc_hash):
    svc = current_app.extensions["svc"]
    doc_hash = clean_hash(doc_hash)
    info = svc.chain.lookup(doc_hash)
    if not info["exists"]:
        raise not_found("That certificate is not on the registry.")
    if info["issuer"].lower() != g.university["wallet_address"].lower():
        raise forbidden("Only the university that issued this certificate can revoke it.")
    key = svc.db.decrypt_key(g.university["encrypted_key"])
    result = svc.chain.revoke(key, doc_hash)
    return jsonify({"status": "success", "tx_hash": result["tx_hash"],
                    "block_number": result["block_number"]})
