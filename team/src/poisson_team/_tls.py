"""The team's certificate (deploy's HTTPS question).

A made certificate is ECDSA P-256 with the address as its one subject name, valid 825 days
(macOS and iOS refuse a TLS server certificate valid longer, even one a person
trusts). Deploy run again makes a new one once fewer than 30 days are left. The standard
library cannot make a key, so `openssl` (in the image, from Debian at the base image's digest)
makes and reads them.
"""

from __future__ import annotations

import hashlib
import ipaddress
import os
import shutil
import ssl
import subprocess
import tempfile
import time
from pathlib import Path

DAYS = 825
RENEW_DAYS = 30


def _openssl(*args: str) -> subprocess.CompletedProcess:
    tool = shutil.which("openssl") or "openssl"
    return subprocess.run([tool, *args], capture_output=True, timeout=60, check=False)


def subject_name(address: str) -> str:
    try:
        ipaddress.ip_address(address)
        return f"IP:{address}"
    except ValueError:
        return f"DNS:{address}"


def make(address: str) -> tuple[bytes, bytes]:
    """A new certificate and key for `address`, as PEM bytes."""
    folder = Path(tempfile.mkdtemp(prefix="poisson-team-tls-"))
    try:
        os.chmod(folder, 0o700)
        cert, key = folder / "cert.pem", folder / "key.pem"
        common_name = address if len(address) <= 64 else "poisson-team"
        done = _openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-keyout", str(key), "-out", str(cert), "-days", str(DAYS), "-subj", f"/CN={common_name}",
                        "-addext", f"subjectAltName={subject_name(address)}", "-addext", "basicConstraints=critical,CA:FALSE",
                        "-addext", "keyUsage=critical,digitalSignature", "-addext", "extendedKeyUsage=serverAuth")
        if done.returncode != 0:
            raise RuntimeError("openssl could not make the certificate: " + done.stderr.decode("utf-8", "replace").strip())
        return cert.read_bytes(), key.read_bytes()
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def fingerprint(cert_pem: bytes) -> str:
    """The SHA-256 fingerprint as browsers show it: upper-case hex pairs joined by colons."""
    der = ssl.PEM_cert_to_DER_cert(cert_pem.decode("ascii"))
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def days_left(cert: Path) -> int | None:
    done = _openssl("x509", "-in", str(cert), "-noout", "-enddate")
    if done.returncode != 0:
        return None
    text = done.stdout.decode("ascii", "replace").strip().partition("=")[2]
    try:
        ends = ssl.cert_time_to_seconds(text)
    except ValueError:
        return None
    return int((ends - time.time()) // 86400)


def names(cert: Path) -> set[str]:
    done = _openssl("x509", "-in", str(cert), "-noout", "-ext", "subjectAltName")
    found = set()
    for part in done.stdout.decode("utf-8", "replace").replace("\n", ",").split(","):
        part = part.strip()
        if part.startswith("DNS:"):
            found.add(part[4:].lower())
        elif part.startswith("IP Address:"):
            found.add(part[len("IP Address:"):].lower())
    return found


def names_address(cert: Path, address: str) -> bool:
    return address.lower() in names(cert)


def check_pair(cert: Path, key: Path, address: str) -> str | None:
    """The HTTPS question's answer 2: why the team's own files are refused, in one line, or None."""
    if not cert.is_file() or not key.is_file():
        return f"Put the certificate and its key in {cert.parent} as cert.pem and key.pem."
    public = _openssl("x509", "-in", str(cert), "-noout", "-pubkey")
    if public.returncode != 0:
        return f"{cert} does not parse as a PEM certificate."
    private = _openssl("pkey", "-in", str(key), "-pubout")
    if private.returncode != 0:
        return f"{key} does not parse as a PEM private key."
    if public.stdout.strip() != private.stdout.strip():
        return f"{key} is not the key of {cert}."
    if not names_address(cert, address):
        return f"{cert} does not name {address}."
    return None
