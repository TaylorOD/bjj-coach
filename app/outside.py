"""Links out to where a video actually plays, when it isnt on YouTube or in my library.

Only the public page goes out: no tracking or affiliate tags, no logins, nothing on the home network,
and never a NAS path or a token of ours.
"""
import ipaddress
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# host: (name, needs a subscription or a purchase)
PROVIDERS = {
    "youtube.com": ("YouTube", False), "youtu.be": ("YouTube", False),
    "flograppling.com": ("FloGrappling", True), "ufcfightpass.com": ("UFC Fight Pass", True),
    "bjjfanatics.com": ("BJJ Fanatics", True), "submeta.io": ("Submeta", True),
    "jujiclub.com": ("Juji Club", True), "mykajabi.com": ("Kajabi", True),
    "instagram.com": ("Instagram", False), "bilibili.com": ("Bilibili", False), "vk.com": ("VK", False),
}
KEEP = {"v", "t", "list"}  # the only query keys that say which video, everything else is tracking
LOCAL = (".local", ".lan", ".home", ".internal", ".ts.net", ".localhost", "localhost")


def provider(host):
    for key, val in PROVIDERS.items():
        if host == key or host.endswith("." + key):
            return val
    return None


def outside(url, start=None):
    """{provider, url, paid, at} for a public video page, or None if it isnt one we should send people to."""
    try:
        p = urlsplit((url or "").strip())
        host = (p.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or "." not in host or host.endswith(LOCAL):
        return None
    try:
        ipaddress.ip_address(host)
        return None  # a bare address is somebody's server, not a video site
    except ValueError:
        pass
    host = host.removeprefix("www.").removeprefix("m.")
    name, paid = provider(host) or (host, False)
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if k in KEEP]) if name == "YouTube" else ""
    clean = urlunsplit(("https", p.hostname.lower(), p.path, query, ""))
    return {"provider": name, "url": clean, "paid": paid, "at": start}
