"""One password for the whole app.

The server only knows a scrypt hash of the password. Logging in returns a signed token that
lasts 30 days. Wrong guesses are rate limited per address and overall.
"""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque

TOKEN_DAYS = 30
# scrypt settings: 16 MB of memory per guess
N, R, P = 2 ** 14, 8, 1


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${b64(salt)}${b64(digest)}"


def check_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        test = hashlib.scrypt(password.encode(), salt=unb64(salt), n=int(n), r=int(r), p=int(p),
                              dklen=len(unb64(digest)), maxmem=128 * 1024 * 1024)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(test, unb64(digest))


class Tokens:
    def __init__(self, secret: bytes):
        self.secret = secret

    def make(self, days=TOKEN_DAYS) -> str:
        body = b64(json.dumps({"exp": int(time.time() + days * 86400), "n": secrets.token_hex(4)}).encode())
        return body + "." + b64(hmac.new(self.secret, body.encode(), hashlib.sha256).digest())

    def valid(self, token: str) -> bool:
        try:
            body, sig = token.split(".")
            good = hmac.new(self.secret, body.encode(), hashlib.sha256).digest()
            if not hmac.compare_digest(good, unb64(sig)):
                return False
            return json.loads(unb64(body))["exp"] > time.time()
        except (ValueError, KeyError, TypeError):
            return False


class Limiter:
    """Wrong guesses allowed: a few per address every 15 minutes, and a few dozen an hour overall."""

    def __init__(self, per_address=5, overall=30):
        self.per_address, self.overall = per_address, overall
        self.misses, self.all_misses = {}, deque()
        self.lock = threading.Lock()

    def _trim(self, now):
        while self.all_misses and now - self.all_misses[0] > 3600:
            self.all_misses.popleft()
        for addr in list(self.misses):
            q = self.misses[addr]
            while q and now - q[0] > 900:
                q.popleft()
            if not q:
                del self.misses[addr]

    def blocked(self, addr) -> bool:
        with self.lock:
            now = time.time()
            self._trim(now)
            return len(self.misses.get(addr, ())) >= self.per_address or len(self.all_misses) >= self.overall

    def miss(self, addr):
        with self.lock:
            now = time.time()
            self.misses.setdefault(addr, deque()).append(now)
            self.all_misses.append(now)


if __name__ == "__main__":
    # makes the BJJ_PASSWORD_HASH value without the password ever being shown or saved
    import getpass
    first = getpass.getpass("New password: ")
    if len(first) < 12:
        raise SystemExit("Use at least 12 characters.")
    if getpass.getpass("Same password again: ") != first:
        raise SystemExit("Those didnt match.")
    print("\nPut this in the app's secrets file as BJJ_PASSWORD_HASH:\n")
    print(hash_password(first))
