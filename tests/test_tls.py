"""Whose certificates the editor takes (backend/tls.py): a server with a certificate of the company's
own authority, over real TLS."""

import datetime
import http.server
import ssl
import threading

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from websockets.sync.client import connect
from websockets.sync.server import serve

import tls

PEM, RAW = serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8


def _name(text):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


@pytest.fixture(scope="module")
def company(tmp_path_factory):
    """(the authority's file, a server's TLS context) — the authority as many a company's: no key identifiers."""
    folder = tmp_path_factory.mktemp("tls")
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())

    def certificate(subject, public, *extensions):
        made = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name("Company authority"))
                .public_key(public).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=9)))
        for extension, critical in extensions:
            made = made.add_extension(extension, critical)
        return made.sign(ca_key, hashes.SHA256()).public_bytes(PEM)

    (folder / "ca.pem").write_bytes(certificate("Company authority", ca_key.public_key(), (x509.BasicConstraints(True, None), True)))
    (folder / "server.pem").write_bytes(
        key.private_bytes(PEM, RAW, serialization.NoEncryption())
        + certificate("localhost", key.public_key(), (x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(folder / "server.pem")
    return folder / "ca.pem", server


@pytest.fixture
def address(company):
    class Hello(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_):
            pass

    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hello)
    web.socket = company[1].wrap_socket(web.socket, server_side=True)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield f"https://localhost:{web.server_port}/"
    web.shutdown()
    web.server_close()


@pytest.fixture(autouse=True)
def machine(monkeypatch):
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "CE_CA_FILE"):
        monkeypatch.delenv(name, raising=False)
    tls._context.cache_clear()
    yield
    tls._context.cache_clear()


def test_an_authority_nobody_told_the_machine_about_is_refused(address):
    with pytest.raises(httpx.ConnectError):
        httpx.get(address, verify=tls.context())


@pytest.mark.parametrize("name", ["CE_CA_FILE", "SSL_CERT_FILE"])
def test_the_companys_authority_in_a_file(address, company, monkeypatch, name):
    monkeypatch.setenv(name, str(company[0]))
    assert httpx.get(address, verify=tls.context()).status_code == 204
    public = len(tls.context().get_ca_certs())
    assert public > 50 if name == "CE_CA_FILE" else public == 1  # beside the public ones, or in their place, as httpx has it


def test_the_companys_authority_in_the_systems_bundle(address, company, monkeypatch):
    monkeypatch.setattr(tls, "BUNDLES", ("/nowhere.pem", str(company[0])))
    assert httpx.get(address, verify=tls.context()).status_code == 204


def test_a_file_that_isnt_one_leaves_the_public_ones(tmp_path, monkeypatch):
    (tmp_path / "ca.pem").write_text("not a certificate")
    for path in (tmp_path / "ca.pem", tmp_path / "gone.pem"):
        monkeypatch.setenv("CE_CA_FILE", str(path))
        assert len(tls.context().get_ca_certs()) > 50


def test_the_hands_channel_goes_by_the_same(company, monkeypatch):
    monkeypatch.setenv("CE_CA_FILE", str(company[0]))
    with serve(lambda ws: ws.send("hi"), "127.0.0.1", 0, ssl=company[1]) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with connect(f"wss://localhost:{server.socket.getsockname()[1]}", ssl=tls.context()) as ws:
            assert ws.recv() == "hi"
        server.shutdown()


def test_every_connection_of_the_editor_asks_for_it():
    """A new httpx call without verify= would refuse a company's own authority, and only there."""
    import re
    from pathlib import Path
    for path in Path(tls.__file__).parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for call in re.finditer(r"httpx\.(?:Client|AsyncClient|get|post|stream|request)\(", text):
            assert "verify=tls.context()" in text[call.end():call.end() + 160], f"{path.name}: {text[call.start():call.end() + 60]}"
