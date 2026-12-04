"""Safe web access for Neural: look things up and read pages.

Everything fetched is untrusted. Pages are returned as plain text (scripts and styles removed) and
must be fenced with untrusted.fence() before any model sees them. Requests to your own computer and
local network are refused (so a web page or a skill can never make Neural poke at Ollama, the Neural
server, your router, or cloud metadata addresses).
"""
import ipaddress
import re
import socket
import urllib.parse
from html.parser import HTMLParser

import requests

MAX_BYTES = 2_000_000
MAX_TEXT = 40_000
ALLOWED_PORTS = {80, 443, 8080, 8443}
USER_AGENT = "Mozilla/5.0 (compatible; NeuralAssistant/1.5; +local)"
TEXT_TYPES = ("text/html", "text/plain", "application/xhtml", "application/json", "text/markdown", "application/xml", "text/xml")


class WebError(Exception):
    pass


def check_url(url):
    """Raise WebError unless the URL is a normal public http(s) address. Returns the parsed URL."""
    try:
        u = urllib.parse.urlsplit((url or "").strip())
    except ValueError:
        raise WebError("That isn't a valid web address.")
    if u.scheme not in ("http", "https"):
        raise WebError("Only http and https addresses are allowed.")
    if u.username or u.password:
        raise WebError("Addresses with a username or password in them are not allowed.")
    host = (u.hostname or "").strip(".").lower()
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home")):
        raise WebError("That address points at this computer or the local network, so I won't open it.")
    port = u.port or (443 if u.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise WebError(f"Port {port} isn't allowed.")
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise WebError("I couldn't find that website.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        mapped = getattr(ip, "ipv4_mapped", None)
        if mapped:
            ip = mapped
        if not ip.is_global:
            raise WebError("That address points at this computer or the local network, so I won't open it.")
    return u


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "canvas", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre", "table", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self._skip, self._in_title = [], "", 0, False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP and tag != "head":
            self._skip += 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and tag != "head" and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html):
    p = _Text()
    try:
        p.feed(html)
    except Exception:
        pass
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return p.title.strip(), text


def fetch(url, timeout=10, max_redirects=4):
    """Download a page and return {"url","title","text"}. Every redirect is re-checked."""
    cur = url
    for _ in range(max_redirects + 1):
        check_url(cur)
        try:
            r = requests.get(cur, timeout=timeout, headers={"User-Agent": USER_AGENT}, allow_redirects=False, stream=True)
        except requests.RequestException as e:
            raise WebError(f"I couldn't load that page: {type(e).__name__}")
        try:
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                cur = urllib.parse.urljoin(cur, r.headers["Location"])
                continue
            if r.status_code >= 400:
                raise WebError(f"The website answered with an error ({r.status_code}).")
            ctype = (r.headers.get("Content-Type") or "text/plain").split(";")[0].strip().lower()
            if not ctype.startswith(TEXT_TYPES):
                raise WebError(f"That is a {ctype} file, not a page of text.")
            raw = b""
            for chunk in r.iter_content(65536):
                raw += chunk
                if len(raw) > MAX_BYTES:
                    break
            html = raw[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
        finally:
            r.close()
        if "html" in ctype:
            title, text = html_to_text(html)
        else:
            title, text = "", html.strip()
        return {"url": cur, "title": title[:200], "text": text[:MAX_TEXT]}
    raise WebError("Too many redirects.")


class _DDG(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results, self._cur, self._mode = [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self._cur = {"title": "", "url": _unwrap(a.get("href", "")), "snippet": ""}
            self.results.append(self._cur)
            self._mode = "title"
        elif tag == "a" and "result__snippet" in cls and self._cur is not None:
            self._mode = "snippet"

    def handle_endtag(self, tag):
        if tag == "a":
            self._mode = None

    def handle_data(self, data):
        if self._cur is not None and self._mode:
            self._cur[self._mode] += data


def _unwrap(href):
    if href.startswith("//"):
        href = "https:" + href
    q = urllib.parse.urlsplit(href)
    if q.netloc.endswith("duckduckgo.com") and q.path.startswith("/l/"):
        target = urllib.parse.parse_qs(q.query).get("uddg")
        if target:
            return target[0]
    return href


def search(query, max_results=5, timeout=10):
    """Web search (DuckDuckGo's plain HTML page). Returns [{"title","url","snippet"}]. Untrusted."""
    query = (query or "").strip()[:200]
    if not query:
        return []
    try:
        r = requests.get("https://html.duckduckgo.com/html/", params={"q": query}, timeout=timeout,
                         headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
    except requests.RequestException as e:
        raise WebError(f"The search failed: {type(e).__name__}")
    p = _DDG()
    p.feed(r.text)
    out = []
    for item in p.results:
        try:
            check_url(item["url"])
        except WebError:
            continue
        out.append({"title": item["title"].strip()[:200], "url": item["url"], "snippet": item["snippet"].strip()[:300]})
        if len(out) >= max_results:
            break
    return out
