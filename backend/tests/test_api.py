"""End-to-end API tests against a local chain."""
import io
import time

import jwt

from conftest import auth, issue, make_pdf, new_university, verify


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.get_json()["connected"] is True


def test_login_wrong_password(ctx, client):
    _, cfg, chain, db = ctx
    email = new_university(cfg, chain, db)
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "nope"})
    assert r.status_code == 401 and r.get_json()["code"] == "UNAUTHENTICATED"


def test_issue_requires_login(client):
    r = client.post("/api/v1/issue", data={})
    assert r.status_code == 401


def test_expired_token_rejected(ctx, client, uni_token):
    _, cfg, *_ = ctx
    claims = jwt.decode(uni_token, cfg.jwt_secret, algorithms=["HS256"])
    claims["exp"] = int(time.time()) - 10
    expired = jwt.encode(claims, cfg.jwt_secret, algorithm="HS256")
    r = client.get("/api/v1/auth/me", headers=auth(expired))
    assert r.status_code == 401 and "expired" in r.get_json()["message"].lower()


def test_issue_then_verify_authentic(client, uni_token):
    pdf = make_pdf()
    r = issue(client, uni_token, pdf)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["tx_hash"].startswith("0x") and len(body["document_hash"]) == 64
    assert body["student_salt"]  # private-metadata mode returns the salt

    v = verify(client, pdf).get_json()
    assert v["status"] == "verified"
    d = v["data"]
    assert d["issuer_name"] == "Test University" and d["block_number"] == body["block_number"]
    assert d["tx_hash"] == body["tx_hash"] and d["ipfs_url"]


def test_private_mode_hides_student_name_in_metadata(client, uni_token, ctx):
    import json
    pdf = make_pdf()
    cid = issue(client, uni_token, pdf).get_json()["metadata_cid"]
    meta = json.loads(client.get(f"/api/v1/ipfs/{cid}").data)
    assert "studentName" not in meta and len(meta["studentNameHash"]) == 64
    assert "Asha" not in json.dumps(meta)


def test_tampered_file_is_flagged(client, uni_token):
    pdf = make_pdf()
    assert issue(client, uni_token, pdf).status_code == 201
    tampered = pdf.replace(b"obj", b"0bj", 1)  # tiny edit
    v = verify(client, tampered).get_json()
    assert v["status"] == "not_found"


def test_duplicate_issue_returns_409(client, uni_token):
    pdf = make_pdf()
    assert issue(client, uni_token, pdf).status_code == 201
    r = issue(client, uni_token, pdf)
    assert r.status_code == 409 and r.get_json()["code"] == "ALREADY_ISSUED"


def test_non_whitelisted_wallet_cannot_issue(ctx, client):
    _, cfg, chain, db = ctx
    email = new_university(cfg, chain, db, whitelist=False)
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"}).get_json()["token"]
    r = issue(client, token, make_pdf())
    assert r.status_code == 403 and r.get_json()["code"] == "FORBIDDEN"


def test_rejects_non_pdf_even_with_pdf_extension(client, uni_token):
    r = issue(client, uni_token, b"MZ\x90\x00 definitely an exe")
    assert r.status_code == 400 and r.get_json()["code"] == "INVALID_FILE"
    assert verify(client, b"PK\x03\x04zip", "fake.pdf").status_code == 400


def test_oversize_rejected(client, uni_token):
    big = b"%PDF-" + b"0" * (2 * 1024 * 1024)  # test config caps uploads at 1 MB
    r = issue(client, uni_token, big)
    assert r.status_code == 413 and r.get_json()["code"] == "FILE_TOO_LARGE"


def test_missing_and_bad_fields(client, uni_token):
    r = issue(client, uni_token, make_pdf(), studentName="")
    assert r.status_code == 400 and r.get_json()["code"] == "MISSING_FIELD"
    r = issue(client, uni_token, make_pdf(), graduationYear="1800")
    assert r.status_code == 400


def test_revoke_flow(client, uni_token):
    pdf = make_pdf()
    h = issue(client, uni_token, pdf).get_json()["document_hash"]
    listing = client.get("/api/v1/certificates", headers=auth(uni_token)).get_json()["certificates"]
    assert listing[0]["status"] == "valid"

    r = client.post(f"/api/v1/certificates/{h}/revoke", headers=auth(uni_token))
    assert r.status_code == 200
    v = verify(client, pdf).get_json()
    assert v["status"] == "revoked" and v["data"]["issuer_name"] == "Test University"
    assert client.get(f"/api/v1/verify/{h}").get_json()["status"] == "revoked"

    again = client.post(f"/api/v1/certificates/{h}/revoke", headers=auth(uni_token))
    assert again.status_code == 409
    # revoked hash can't be re-issued
    assert issue(client, uni_token, pdf).status_code == 409


def test_other_university_cannot_revoke(ctx, client, uni_token):
    _, cfg, chain, db = ctx
    h = issue(client, uni_token, make_pdf()).get_json()["document_hash"]
    email = new_university(cfg, chain, db, name="Rival College")
    other = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"}).get_json()["token"]
    r = client.post(f"/api/v1/certificates/{h}/revoke", headers=auth(other))
    assert r.status_code == 403


def test_verify_by_hash_rejects_garbage(client):
    assert client.get("/api/v1/verify/not-a-hash").status_code == 400


def test_security_headers(client):
    r = client.get("/api/v1/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


def test_rate_limit_kicks_in_on_login(ctx):
    import dataclasses
    from app import create_app
    _, cfg, chain, db = ctx
    app = create_app(dataclasses.replace(cfg, rate_limit_enabled=True), chain=chain, db=db)
    c = app.test_client()
    codes = [c.post("/api/v1/auth/login", json={"email": "x@y.z", "password": "p"}).status_code
             for _ in range(7)]
    assert codes[:5] == [401] * 5 and 429 in codes[5:]
    assert c.post("/api/v1/auth/login", json={}).get_json()["code"] == "RATE_LIMITED"
