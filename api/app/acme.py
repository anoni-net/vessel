"""Has a certificate signed over ACME (RFC 8555), proving the name with HTTP-01: the authority fetches an address on the
portal and gets the answer below. Only what app/certs.py needs: one name, a request made elsewhere, no key kept here.

The account is made for the order and forgotten with it. An account key only ties orders together, and there is no
address for the authority to write to (it no longer sends reminders), so there is nothing worth keeping or losing."""

import base64
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.auth import Conn, error

DIRECTORY = "https://acme-v02.api.letsencrypt.org/directory"
TIMEOUT = 10
# the worker waits for the authority to look and to sign: seconds as a rule, and it has other work to go back to
WAIT_SECONDS = 45
MAX_BYTES = 256 * 1024
TOKEN = re.compile(r"[A-Za-z0-9_-]{16,128}")

router = APIRouter()


class AcmeError(Exception):
    pass


@router.get("/.well-known/acme-challenge/{token}")
def challenge(token: str, conn: Conn) -> PlainTextResponse:
    row = conn.execute("SELECT answer FROM acme_challenges WHERE token = %s", (token,)).fetchone() if TOKEN.fullmatch(token) else None
    if row is None:
        raise error(404, "not_found")
    return PlainTextResponse(row[0], headers={"Cache-Control": "no-store"})


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Client:
    def __init__(self, directory: str):
        # only a test's authority has a certificate of its own making
        self.tls = ssl.create_default_context(cafile=os.environ.get("VESSEL_ACME_CA"))
        self.key = ec.generate_private_key(ec.SECP256R1())
        n = self.key.public_key().public_numbers()
        self.jwk = {"crv": "P-256", "kty": "EC", "x": b64(n.x.to_bytes(32, "big")), "y": b64(n.y.to_bytes(32, "big"))}
        self.account: str | None = None
        self.nonce: str | None = None
        self.directory = json.loads(self._open(urllib.request.Request(directory))[1])
        _, _, headers = self.post(self.directory["newAccount"], {"termsOfServiceAgreed": True})
        self.account = headers["Location"]

    def _open(self, request: urllib.request.Request) -> tuple[int, bytes, dict]:
        if not request.full_url.startswith("https://"):
            raise AcmeError("not an https address")
        request.add_header("User-Agent", "vessel-portal")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.tls) as r:
                status, body, headers = r.status, r.read(MAX_BYTES + 1), r.headers
        except urllib.error.HTTPError as e:
            status, body, headers = e.code, e.read(MAX_BYTES), e.headers
        except OSError as e:
            raise AcmeError(f"no answer: {e}") from e
        if len(body) > MAX_BYTES:
            raise AcmeError("answer too long")
        self.nonce = headers.get("Replay-Nonce") or self.nonce
        return status, body, headers

    def post(self, url: str, payload: dict | None, tries: int = 5) -> tuple[int, bytes, dict]:
        """A signed request; without a payload it only reads (POST-as-GET)."""
        if self.nonce is None:
            self._open(urllib.request.Request(self.directory["newNonce"], method="HEAD"))
        nonce, self.nonce = self.nonce, None
        head = {"alg": "ES256", "nonce": nonce, "url": url, **({"kid": self.account} if self.account else {"jwk": self.jwk})}
        protected, body = b64(json.dumps(head).encode()), "" if payload is None else b64(json.dumps(payload).encode())
        r, s = utils.decode_dss_signature(self.key.sign(f"{protected}.{body}".encode(), ec.ECDSA(hashes.SHA256())))
        signed = {"protected": protected, "payload": body, "signature": b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}
        request = urllib.request.Request(url, json.dumps(signed).encode(), {"Content-Type": "application/jose+json"})
        status, answer, headers = self._open(request)
        if status >= 400:
            try:
                problem = json.loads(answer)
            except ValueError:
                problem = {}
            # a nonce can go stale on their side, more than once in a row; each such answer brings a new one
            if tries > 1 and problem.get("type") == "urn:ietf:params:acme:error:badNonce":
                return self.post(url, payload, tries - 1)
            raise AcmeError(f"{status} {problem.get('type', '')} {problem.get('detail', '')}".strip()[:300])
        return status, answer, headers

    def read(self, url: str) -> dict:
        return json.loads(self.post(url, None)[1])

    def wait(self, url: str, until: float, done: set[str], going: set[str]) -> dict:
        while True:
            answer = self.read(url)
            if answer["status"] in done:
                return answer
            if answer["status"] not in going or time.monotonic() > until:
                why = [c["error"].get("detail", "") for c in answer.get("challenges", []) if "error" in c]
                raise AcmeError(f"{answer['status']}: {'; '.join(why) or answer.get('error', '')}"[:300])
            time.sleep(1)

    def answer(self, token: str) -> str:
        """The token and the account key's thumbprint (RFC 7638)."""
        digest = hashes.Hash(hashes.SHA256())
        digest.update(json.dumps(self.jwk, sort_keys=True, separators=(",", ":")).encode())
        return f"{token}.{b64(digest.finalize())}"


def issue(conn, csr_pem: str, name: str) -> str:
    """The certificate and its chain, PEM, for a request that has to be for `name` and nothing else."""
    try:
        csr = x509.load_pem_x509_csr(csr_pem.encode())
        names = csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (ValueError, x509.ExtensionNotFound) as e:
        raise AcmeError("not a certificate request") from e
    if not csr.is_signature_valid or list(names) != [x509.DNSName(name)] or len(csr.subject) > 0:
        raise AcmeError("the request is for something else")
    until = time.monotonic() + WAIT_SECONDS
    tokens = []
    try:
        client = Client(os.environ.get("VESSEL_ACME_DIRECTORY") or DIRECTORY)
        _, body, headers = client.post(client.directory["newOrder"], {"identifiers": [{"type": "dns", "value": name}]})
        order, order_url = json.loads(body), headers["Location"]
        for url in order["authorizations"]:
            authorization = client.read(url)
            if authorization["status"] == "valid":
                continue
            c = next(c for c in authorization["challenges"] if c["type"] == "http-01")
            if not TOKEN.fullmatch(c["token"]):
                raise AcmeError("not a token")
            conn.execute("INSERT INTO acme_challenges (token, answer) VALUES (%s, %s) ON CONFLICT (token) DO UPDATE "
                         "SET answer = EXCLUDED.answer, created_at = now()", (c["token"], client.answer(c["token"])))
            tokens.append(c["token"])
            client.post(c["url"], {})
            client.wait(url, until, {"valid"}, {"pending"})
        client.wait(order_url, until, {"ready"}, {"pending"})
        client.post(order["finalize"], {"csr": b64(csr.public_bytes(serialization.Encoding.DER))})
        order = client.wait(order_url, until, {"valid"}, {"ready", "processing"})
        return client.post(order["certificate"], None)[1].decode("ascii")
    except (KeyError, StopIteration, TypeError, ValueError) as e:
        raise AcmeError(f"an answer that does not read right: {type(e).__name__}") from e
    finally:
        conn.execute("DELETE FROM acme_challenges WHERE token = ANY(%s) OR created_at < now() - interval '1 day'", (tokens,))
