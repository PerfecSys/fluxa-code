"""Whose certificates the editor takes, for the servers of the company: the vault, the Portal, the
assistants' server.

The public authorities (certifi's), and those of this machine: a company with an authority of its
own puts it in the machine's store, as it does for the browsers — Windows' store, or the system's
files on Linux. CE_CA_FILE adds one more, for a server that has it in a file (the assistants'
image). SSL_CERT_FILE and SSL_CERT_DIR go on meaning what they do to httpx: these, and no others.
"""

import logging
import os
import ssl
from functools import lru_cache
from pathlib import Path

import httpx

# where the systems that don't use OpenSSL's own places (/etc/ssl/certs) keep theirs
BUNDLES = ("/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem")
log = logging.getLogger("fluxa-code")


def context() -> ssl.SSLContext:
    """For every connection the editor makes: httpx's verify=, and the websocket's ssl=."""
    return _context(*(os.environ.get(name) for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "CE_CA_FILE")))


@lru_cache(maxsize=4)
def _context(cert_file: str | None, cert_dir: str | None, ca_file: str | None) -> ssl.SSLContext:
    ctx = httpx.create_ssl_context()
    # Python 3.13 asks of an authority's certificate more than the browsers do, and many a company's
    # own doesn't have it (the key identifiers)
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    if not (cert_file or cert_dir):
        ctx.load_default_certs()
        for bundle in BUNDLES:
            _add(ctx, bundle)
    if ca_file:
        _add(ctx, ca_file, warn=True)
    return ctx


def _add(ctx: ssl.SSLContext, path: str, warn: bool = False) -> None:
    try:
        if warn or Path(path).is_file():
            ctx.load_verify_locations(cafile=path)
    except (OSError, ssl.SSLError) as error:
        log.warning("the certificates in %s: %s", path, error)
