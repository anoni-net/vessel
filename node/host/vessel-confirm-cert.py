#!/usr/bin/env python3
"""The confirmation page's certificate (vessel-inspect-confirm.py), renewed by the portal through awgctl-remote. The key
is made here and never leaves the node: the portal takes a request for a certificate, has it signed (api/app/certs.py),
and brings the certificate back.

  csr       print a certificate request for the page's name, made with the node's next key
  install   take the signed certificate and its chain on stdin. It is put in place only if it is for this name, for the
            key the request was made with, signed by an authority this system trusts, and lasts longer than the one in
            use; the page is then restarted and must answer with it, or the one from before goes back
  status    when the certificate in use began and ends, as JSON

Everything the page needs is in one file (confirm/tls.pem, the certificates and then the key), replaced in one step."""

import fcntl
import json
import os
import re
import ssl
import subprocess
import sys
import time
from pathlib import Path

NAME = "vessel-confirm.anoni.net"
D = Path(os.environ.get("VESSEL_NODE_DIR", "/opt/vessel-node")) / "confirm"
CURRENT, NEXT, PREVIOUS = D / "tls.pem", D / "next.key", D / "tls.pem.previous"
UNIT = "vessel-inspect-confirm.service"
MAX_BYTES = 64 * 1024
CERT = re.compile(r"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+-----END CERTIFICATE-----\n")


def die(why: str):
    sys.exit(f"vessel-confirm-cert: {why}")


def openssl(*args: str, stdin: str = "") -> str:
    done = subprocess.run(["openssl", *args], input=stdin, capture_output=True, text=True, timeout=10, check=False)
    if done.returncode:
        raise ValueError((done.stderr.strip().splitlines() or ["openssl failed"])[-1])
    return done.stdout


def ends(cert: str) -> tuple[int, int]:
    """When a certificate begins and ends, in epoch seconds."""
    dates = dict(line.split("=", 1) for line in openssl("x509", "-noout", "-dates", stdin=cert).splitlines())
    return ssl.cert_time_to_seconds(dates["notBefore"]), ssl.cert_time_to_seconds(dates["notAfter"])


def write(path: Path, text: str) -> None:
    """Whole or not at all, and root's alone from the start."""
    tmp = path.with_name(path.name + ".new")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def csr() -> None:
    if not NEXT.exists():
        write(NEXT, openssl("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"))
    print(openssl("req", "-new", "-key", str(NEXT), "-subj", "/", "-addext", f"subjectAltName=DNS:{NAME}"), end="")


def restart_and_check(cert: str) -> bool:
    """Whether the page, started again, answers with this certificate."""
    subprocess.run(["systemctl", "restart", UNIT], capture_output=True, timeout=10, check=False)
    want = openssl("x509", "-noout", "-fingerprint", "-sha256", stdin=cert)
    for _ in range(8):
        time.sleep(0.5)
        try:
            pid = subprocess.run(["docker", "inspect", "-f", "{{.State.Pid}}", "vessel-node"],
                                 capture_output=True, text=True, timeout=5, check=True).stdout.strip()
            served = subprocess.run(["nsenter", "-t", pid, "-n", "openssl", "s_client", "-connect", "10.8.1.1:443",
                                     "-servername", NAME], input="", capture_output=True, text=True, timeout=5, check=False)
            if openssl("x509", "-noout", "-fingerprint", "-sha256", stdin=served.stdout) == want:
                return True
        except (ValueError, subprocess.SubprocessError):
            continue
    return False


def install() -> None:
    text = sys.stdin.read(MAX_BYTES + 1).replace("\r\n", "\n")
    certs = CERT.findall(text)
    if len(text) > MAX_BYTES or not certs or CERT.sub("", text).strip():
        die("not certificates")
    if not NEXT.exists():
        die("no request was made here")
    leaf, chain = certs[0], certs[1:]
    key = NEXT.read_text()
    untrusted = D / "chain.new"
    write(untrusted, "".join(chain) or leaf)
    try:
        if openssl("x509", "-noout", "-pubkey", stdin=leaf) != openssl("pkey", "-pubout", stdin=key):
            die("not for the key made here")
        # authorities this system trusts; only a test names another
        ca = os.environ.get("VESSEL_CONFIRM_CA")
        openssl("verify", *(["-CAfile", ca, "-no-CApath", "-no-CAstore"] if ca else []), "-purpose", "sslserver",
                "-verify_hostname", NAME, "-untrusted", str(untrusted), stdin=leaf)
        if CURRENT.exists() and ends(leaf)[1] <= ends(CERT.findall(CURRENT.read_text())[0])[1]:
            die("does not last longer than the one in use")
    except ValueError as e:
        die(f"refused: {e}")
    finally:
        untrusted.unlink(missing_ok=True)
    before = CURRENT.read_text() if CURRENT.exists() else None
    if before is not None:
        write(PREVIOUS, before)
    write(CURRENT, "".join(certs) + key)
    if not restart_and_check(leaf):
        # with none from before, the page goes back to the certificate put there by hand (vessel-inspect-confirm.py)
        if before is None:
            CURRENT.unlink()
        else:
            os.replace(PREVIOUS, CURRENT)
        subprocess.run(["systemctl", "restart", UNIT], capture_output=True, timeout=10, check=False)
        die("the page did not start with it; the one from before is back")
    PREVIOUS.unlink(missing_ok=True)
    # the next request gets a key of its own
    NEXT.unlink()
    status()


def status() -> None:
    begins = expires = None
    if CURRENT.exists():
        try:
            begins, expires = ends(CERT.findall(CURRENT.read_text())[0])
        except (IndexError, ValueError):
            pass  # not readable is the same as not there: a new one is wanted
    print(json.dumps({"name": NAME, "not_before": begins, "not_after": expires}))


def main() -> None:
    commands = {"csr": csr, "install": install, "status": status}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        die("csr | install | status")
    os.umask(0o077)
    D.mkdir(mode=0o700, exist_ok=True)
    with open(D / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        commands[sys.argv[1]]()


if __name__ == "__main__":
    main()
