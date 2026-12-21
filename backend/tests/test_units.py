import hashlib
import io

import pytest
import responses
from werkzeug.datastructures import FileStorage  # noqa: F401

from services.hashing import hash_pdf
from services.ipfs import IPFSService
from utils.errors import ApiError
from utils.validators import clean_hash, clean_text, clean_year
from conftest import make_pdf


class Cfg:  # minimal config stand-in for the IPFS service
    ipfs_mode = "pinata"
    pinata_jwt = "jwt"
    ipfs_gateway = "https://gw.example/ipfs/"
    db_path = "/tmp/x/db"


def test_hash_matches_known_vector():
    # Expected value computed independently with `sha256sum`
    digest, size = hash_pdf(io.BytesIO(b"%PDF-"))
    assert digest == "38523c087796e5d5dd1cf9bad1fb026781a838dd9dd2cf8af58b9f6502a46778"
    assert size == 5


def test_hash_large_file_streams_in_chunks():
    data = b"%PDF-" + b"x" * (300 * 1024)
    digest, size = hash_pdf(io.BytesIO(data))
    assert digest == hashlib.sha256(data).hexdigest() and size == len(data)


def test_one_byte_change_changes_hash():
    a, _ = hash_pdf(io.BytesIO(make_pdf("a")))
    b, _ = hash_pdf(io.BytesIO(make_pdf("b")))
    assert a != b


@pytest.mark.parametrize("data", [b"", b"PK\x03\x04 not a pdf", b"<html>%PDF-</html>"])
def test_non_pdf_rejected(data):
    with pytest.raises(ApiError) as e:
        hash_pdf(io.BytesIO(data))
    assert e.value.code == "INVALID_FILE"


def test_validators():
    assert clean_text("  Asha\x00 Verma ", "x") == "Asha Verma"
    with pytest.raises(ApiError):
        clean_text("   ", "x")
    with pytest.raises(ApiError):
        clean_year("1800")
    with pytest.raises(ApiError):
        clean_year("abc")
    assert clean_hash("0x" + "ab" * 32) == "ab" * 32
    with pytest.raises(ApiError):
        clean_hash("nothex")


@responses.activate
def test_pinata_pin_json_success():
    responses.add(responses.POST, "https://api.pinata.cloud/pinning/pinJSONToIPFS",
                  json={"IpfsHash": "bafyTEST"}, status=200)
    assert IPFSService(Cfg()).pin_json({"a": 1}, "n") == "bafyTEST"
    assert responses.calls[0].request.headers["Authorization"] == "Bearer jwt"


@responses.activate
def test_pinata_retries_server_errors_then_succeeds(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    url = "https://api.pinata.cloud/pinning/pinJSONToIPFS"
    responses.add(responses.POST, url, status=503)
    responses.add(responses.POST, url, json={"IpfsHash": "bafyOK"}, status=200)
    assert IPFSService(Cfg()).pin_json({}, "n") == "bafyOK"
    assert len(responses.calls) == 2


@responses.activate
def test_pinata_does_not_retry_client_errors(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    responses.add(responses.POST, "https://api.pinata.cloud/pinning/pinJSONToIPFS", status=401)
    with pytest.raises(ApiError) as e:
        IPFSService(Cfg()).pin_json({}, "n")
    assert e.value.code == "IPFS_FAILURE" and len(responses.calls) == 1


@responses.activate
def test_pinata_gives_up_after_three_attempts(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    responses.add(responses.POST, "https://api.pinata.cloud/pinning/pinJSONToIPFS", status=500)
    with pytest.raises(ApiError):
        IPFSService(Cfg()).pin_json({}, "n")
    assert len(responses.calls) == 3
