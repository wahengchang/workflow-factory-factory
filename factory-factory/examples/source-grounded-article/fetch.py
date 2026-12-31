"""S0: snapshot the input Markdown and its direct links (one layer). Usage: fetch.py INPUT_MD OUT_JSON"""
import http.client
import ipaddress
import json
import math
import re
import socket
import sys
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

CAP = 120000      # characters kept per linked source
TOTAL = 240000    # characters kept across all linked sources
BYTES = 4_000_000 # download limit
URL = re.compile(r'https?://[^\s)\]>"\'`，。、；：！？（）《》【】「」『』]+')

class Captured(list):
    """Blocks plus whether the download itself was cut."""
    def __init__(self, blocks, cut=False):
        super().__init__(blocks); self.cut = cut

class Blocks(HTMLParser):
    KEEP = {'p', 'h1', 'h2', 'h3', 'h4', 'li', 'pre', 'blockquote', 'td', 'dt', 'dd'}
    SKIP = {'script', 'style', 'nav', 'header', 'footer', 'aside', 'svg', 'noscript'}
    def __init__(self):
        super().__init__(); self.out = []; self.buf = []; self.skip = 0
    def flush(self):
        t = ' '.join(''.join(self.buf).split()); self.buf = []
        if len(t) > 1: self.out.append(t)
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP: self.skip += 1
        elif tag in self.KEEP or tag in ('div', 'br', 'tr'): self.flush()
    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip: self.skip -= 1
        elif tag in self.KEEP or tag == 'div': self.flush()
    def handle_data(self, d):
        if not self.skip: self.buf.append(d)

def endpoint(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError("expected a public HTTP(S) URL without credentials")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    ips = {ipaddress.ip_address(item[4][0]) for item in addresses}
    if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips):
        raise ValueError("non-public address refused")
    return parts, port, addresses[0][4][0]


def request_page(url):
    for _ in range(6):
        parts, port, address = endpoint(url)
        connect = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        conn = connect(parts.hostname, port, timeout=30)

        # Keep the original hostname for TLS and bind the socket to the checked address.
        def pinned_connection(_target, timeout, source_address):
            return socket.create_connection((address, port), timeout, source_address)

        conn._create_connection = pinned_connection
        path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
        try:
            conn.request("GET", path, headers={"User-Agent": "factory-article/1"})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urllib.parse.urljoin(url, response.getheader("Location"))
                continue
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            return response.headers, response.read(BYTES + 1)
        finally:
            conn.close()
    raise ValueError("too many redirects")


def get(url):
    headers, raw = request_page(url)
    kind = headers.get_content_type()
    data = raw[:BYTES].decode(headers.get_content_charset() or "utf8", "replace")
    if kind == "text/html":
        parser = Blocks()
        parser.feed(data)
        parser.flush()
        blocks = parser.out
    elif kind.startswith("text/"):
        blocks = [part.strip() for part in re.split(r"\n\s*\n", data) if part.strip()]
    else:
        raise ValueError("unsupported content type " + kind)
    return Captured(blocks, len(raw) > BYTES)


def select(blocks, query, cap=CAP):
    """Keep everything if small; else rank by term overlap with the input and keep original order."""
    pieces = [b[i:i + 2000] for b in blocks for i in range(0, len(b), 2000)]  # split, never drop
    numbered = [(f'P{i}', b) for i, b in enumerate(pieces, 1)]
    if sum(len(b) for _, b in numbered) <= cap: return dict(numbered), False
    stop = {'https', 'http', 'www', 'html', 'com', 'org', 'the', 'and', 'for'}
    terms = {w.lower()[:6] for w in re.findall(r'[A-Za-z][A-Za-z0-9_-]{2,}|\d{3}', query) if w.lower() not in stop}
    low = [b.lower() for _, b in numbered]
    weight = {t: math.log((len(low) + 1) / (1 + sum(t in x for x in low))) for t in terms}
    own = [sum(weight[t] for t in terms if t in x) for x in low]
    ranked = list(own)
    for i, (_, b) in enumerate(numbered):  # a matching short heading carries its section
        if len(b) < 90 and own[i]:
            for j in range(i + 1, min(i + 10, len(numbered))): ranked[j] = max(ranked[j], own[i] * 1.2 + own[j] * 0.2)
    def score(i): return (-ranked[i], i)
    keep, size = set(), 0
    for i in sorted(range(len(numbered)), key=score):
        if size + len(numbered[i][1]) > cap: continue
        keep.add(i); size += len(numbered[i][1])
    return dict(numbered[i] for i in sorted(keep)), True

def snapshot(text):
    lines = {f'L{i}': l.strip() for i, l in enumerate(text.split('\n'), 1) if l.strip()}
    sources = [dict(id='IN', url=None, status='ok', truncated=False, blocks=lines)]
    found = list(dict.fromkeys(u.rstrip('.,:;') for u in URL.findall(text)))
    urls = found[:10]
    for n, url in enumerate(urls, 1):
        s = dict(id=f'S{n}', url=url, status='ok', truncated=False, blocks={}, total_blocks=0)
        try:
            got = get(url)
            s['blocks'], dropped = select(got, text, min(CAP, TOTAL // len(urls)))
            s['total_blocks'] = sum((len(b) + 1999) // 2000 for b in got)
            s['truncated'] = dropped or getattr(got, 'cut', False)
            if not s['blocks']: raise ValueError('no readable text')
        except Exception as e:
            s['status'] = 'failed'; s['error'] = f'{type(e).__name__}: {e}'[:200]
        sources.append(s)
    for n, url in enumerate(found[10:], 11):  # over the link limit: recorded, never silently ignored
        sources.append(dict(id=f'S{n}', url=url, status='failed', truncated=False, blocks={}, total_blocks=0, error='link limit'))
    return sources

if __name__ == '__main__':
    out = snapshot(Path(sys.argv[1]).read_text(encoding='utf8'))
    Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf8')
    for s in out: print(s['id'], s['status'], len(s['blocks']), s['truncated'], s['url'] or '', s.get('error', ''))
