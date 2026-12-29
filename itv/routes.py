"""Capped zero-spend search, public fetch and advisory text routes (PLAN "Skeptical audit,
listicle cap, and routing"; AC-11).

    routes = Routes(ledger=Ledger(path))
    routes.search(query)            -> {"route", "results": [{"url", "title", "snippet"}]}
    routes.fetch(url)               -> {"route", "url", "content_type", "text"}
    routes.fetch(url, exact=True)   -> the same, direct route only
    routes.complete(prompt, schema) -> dict matching `schema`
    routes.video(video_id)          -> `itv.video.read`: a YouTube video's captions and channel

The route list is fixed: SearXNG then Tavily free; direct fetch then keyless Jina Reader;
one Gemini model then one OpenRouter `:free` model. When every route in a chain fails or is
spent, RouteDeferred names why per route. There is no other, and no metered, fallback.

Every call is charged to the ledger before it is sent, so a timeout or lost reply still
counts. The hosted model gets no tools; the only thing written locally is the ledger.
Fetched pages, search results and model output are untrusted evidence for the caller.
"""
import codecs
import fcntl
import http.client
import ipaddress
import json
import os
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin, urlsplit

from itv import video as _video
from secrets_lib import load_secret as _load_secret

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
TAVILY_URL = "https://api.tavily.com/search"
JINA_URL = "https://r.jina.ai/"

# A model not listed here is never called, whatever the config says.
ALLOWED_MODELS = {
    "gemini": ("gemini-3.5-flash-lite",),
    "openrouter": ("nvidia/nemotron-3-super-120b-a12b:free",
                   "nvidia/nemotron-3-ultra-550b-a55b:free"),
}
# Provider free-tier ceilings that config can lower but never raise.
OPENROUTER_FREE_REQUESTS_PER_DAY = 50
TAVILY_FREE_CREDITS_PER_MONTH = 1000

_CHARSETS = frozenset(codecs.lookup(name).name for name in (
    "utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be",
    "ascii", *(f"iso-8859-{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16)),
    *(f"cp125{n}" for n in range(9)), "cp874", "cp850", "cp866", "koi8-r", "koi8-u", "mac-roman",
    "shift_jis", "cp932", "euc-jp", "iso2022_jp", "euc-kr", "cp949", "gbk", "gb2312", "gb18030",
    "big5", "big5hkscs", "cp950", "tis-620"))
_TEXT_TYPES = ("text/", "application/json", "application/xhtml+xml", "application/xml")
_REDIRECTS = (301, 302, 303, 307, 308)
_USER_AGENT = "itv-routes/1"
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


@dataclass(frozen=True)
class Config:
    """Caps are per UTC day unless named otherwise."""
    searxng_url: str = "http://127.0.0.1:8888/search"  # operator-set, so loopback is allowed
    searxng_engines: tuple[str, ...] = ("duckduckgo", "google cse", "yahoo")
    searxng_requests_per_day: int = 200
    tavily_requests_per_day: int = 30
    tavily_credits_per_month: int = 900
    direct_requests_per_day: int = 300
    jina_requests_per_day: int = 100
    youtube_requests_per_day: int = 10
    gemini_model: str = ALLOWED_MODELS["gemini"][0]
    gemini_requests_per_day: int = 100
    gemini_tokens_per_day: int = 200_000
    openrouter_model: str = ALLOWED_MODELS["openrouter"][0]
    openrouter_requests_per_day: int = OPENROUTER_FREE_REQUESTS_PER_DAY
    openrouter_tokens_per_day: int = 200_000
    max_prompt_bytes: int = 24_000
    max_output_tokens: int = 2048
    api_timeout_s: float = 60.0
    fetch_timeout_s: float = 20.0
    max_response_bytes: int = 2_000_000
    max_redirects: int = 5


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict = field(default_factory=dict)  # lower-case names
    body: bytes = b""


class TransportError(Exception):
    """str() is a short reason code: timeout, too_large, connection_error."""


class UnsafeURL(Exception):
    """The URL, or a redirect from it, is not a public web address. No route gets it."""


# Reasons that come from the request itself: another post can still get through.
_POST_REASONS = frozenset({"schema_mismatch", "prompt_too_large"})


class RouteDeferred(Exception):
    @property
    def post_caused(self):
        """True when any route refused this request for what it is. A model that answered in the
        wrong shape is up, whatever the other route says."""
        return not _POST_REASONS.isdisjoint(self.reasons.values())

    def __init__(self, reasons):
        self.reasons = dict(reasons)
        super().__init__(", ".join(f"{k}: {v}" for k, v in self.reasons.items()))


class _Failed(Exception):
    """One route failed; the message is the reason. Never carries keys or response bodies."""


# ---- transport ----

def resolve_host(host):
    return [info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]


def http_send(method, url, headers, body, ip, timeout, max_bytes, *,
              connect=socket.create_connection, ssl_context=None):
    """One request, no redirects, no proxy. `ip`, when given, is the address connected to,
    so a second DNS answer cannot change the target; TLS still verifies the URL's host.
    `timeout` bounds the whole exchange and `max_bytes` the body."""
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    deadline = time.monotonic() + timeout
    sock = handle = watchdog = None
    expired = threading.Event()

    def abort(raw):
        expired.set()
        try:
            raw.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    try:
        sock = connect((ip or parts.hostname, port), timeout=timeout)
        # A per-read timeout never fires on a peer that trickles bytes; the watchdog does.
        # It holds a duplicate because TLS wrapping detaches the original socket object.
        handle = sock.dup()
        watchdog = threading.Timer(max(deadline - time.monotonic(), 0), abort, [handle])
        watchdog.daemon = True
        watchdog.start()
        if secure:
            context = ssl_context or ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=parts.hostname)
        connection = http.client.HTTPConnection(parts.hostname, port)
        connection.sock = sock
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        if port != (443 if secure else 80):
            host = f"{host}:{port}"
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request(method, path, body=body, headers={
            "Host": host, "User-Agent": _USER_AGENT, "Accept-Encoding": "identity",
            "Connection": "close", **headers})
        response = connection.getresponse()
        data = bytearray()
        while True:
            chunk = response.read1(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > max_bytes:
                raise TransportError("too_large")
        if expired.is_set():
            raise TransportError("timeout")
        if response.length:  # closed before Content-Length was delivered
            raise TransportError("connection_error")
        return Response(response.status, {k.lower(): v for k, v in response.getheaders()}, bytes(data))
    except TransportError:
        raise
    except (OSError, http.client.HTTPException, ValueError) as e:
        timed_out = expired.is_set() or isinstance(e, TimeoutError)
        raise TransportError("timeout" if timed_out else "connection_error") from None
    finally:
        if watchdog:
            watchdog.cancel()
            watchdog.join()
        for opened in (sock, handle):
            if opened:
                opened.close()


def _is_public(address):
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if ip.version == 6:
        if ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip in _NAT64 or ip.is_site_local:
            return False  # tunnelled or legacy forms can reach private IPv4
    return ip.is_global and not ip.is_multicast


def public_target(url, resolve=resolve_host):
    """(url, ip) for a public http(s) URL on its default port, else UnsafeURL. Every
    resolved address must be public. An unresolvable host fails as dns_failure."""
    if any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in url):
        raise UnsafeURL("control or space character in URL")
    try:
        url.encode()
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        raise UnsafeURL("unparseable URL") from None
    if parts.scheme not in ("http", "https") or not host:
        raise UnsafeURL("not an http(s) URL")
    if parts.username is not None or parts.password is not None:
        raise UnsafeURL("URL carries credentials")
    if port not in (None, 443 if parts.scheme == "https" else 80):
        raise UnsafeURL("non-default port")
    try:
        addresses = resolve(host)
    except (OSError, UnicodeError):
        raise _Failed("dns_failure") from None
    if not addresses:
        raise _Failed("dns_failure")
    if not all(_is_public(a) for a in addresses):
        raise UnsafeURL("address is not public")
    netloc = f"[{host}]" if ":" in host else host
    safe = "/:@!$&'()*+,;=-._~%?"
    clean = f"{parts.scheme}://{netloc}{quote(parts.path, safe=safe) or '/'}"
    if parts.query:
        clean += "?" + quote(parts.query, safe=safe)
    return clean, addresses[0]


# ---- caps ----

class Ledger:
    """Usage per route per UTC day and month, in one locked JSON file so caps survive
    restarts and concurrent runs. An unreadable file defers everything."""

    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.clock = clock

    def _keys(self, route):
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        return f"{route}|day|{now:%Y-%m-%d}", f"{route}|month|{now:%Y-%m}"

    def _update(self, change):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path.with_name(self.path.name + ".lock"), "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                data = json.loads(self.path.read_text()) if self.path.exists() else {}
                result = change(data)
                temporary = self.path.with_name(self.path.name + ".tmp")
                with open(temporary, "w") as handle:
                    json.dump(data, handle)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, self.path)
                return result
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            raise _Failed("ledger_unreadable") from None

    def reserve(self, route, *, requests_per_day, tokens=0, tokens_per_day=None,
                credits=0, credits_per_month=None):
        """Charge one request up front, or fail with the cap it would breach."""
        def change(data):
            day_key, month_key = self._keys(route)
            day = data.setdefault(day_key, {"requests": 0, "tokens": 0, "credits": 0})
            month = data.setdefault(month_key, {"credits": 0})
            if day["requests"] + 1 > requests_per_day:
                return "cap:requests"
            if tokens_per_day is not None and day["tokens"] + tokens > tokens_per_day:
                return "cap:tokens"
            if credits_per_month is not None and month["credits"] + credits > credits_per_month:
                return "cap:credits"
            day["requests"] += 1
            day["tokens"] += tokens
            day["credits"] += credits
            month["credits"] += credits
            return None
        refused = self._update(change)
        if refused:
            raise _Failed(refused)

    def settle(self, route, reserved, used):
        """Replace a token reservation with the provider's reported count. Across midnight
        the reservation just stands."""
        def change(data):
            day = data.get(self._keys(route)[0])
            if day and day["tokens"] >= reserved:
                day["tokens"] += used - reserved
        self._update(change)


# ---- schema ----

_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
          "number": (int, float), "boolean": bool, "null": type(None)}
_KEYWORDS = {"type", "properties", "required", "items", "enum", "additionalProperties",
             "title", "description"}


def _check_schema(schema, *, root=False):
    """Refuse constraints _matches would silently ignore."""
    unknown = set(schema) - _KEYWORDS
    kind = schema.get("type", "object")
    if unknown or schema.get("additionalProperties", True) not in (True, False) \
            or not isinstance(kind, str) or kind not in _TYPES \
            or (root and kind != "object"):
        raise ValueError(f"unsupported schema: {sorted(unknown) or schema}")
    for child in [*schema.get("properties", {}).values(), *([schema["items"]] if "items" in schema else [])]:
        _check_schema(child)


def _matches(value, schema):
    kind = schema.get("type")
    if kind:
        if not isinstance(value, _TYPES[kind]) or (isinstance(value, bool) and kind != "boolean"):
            return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if any(name not in value for name in schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and set(value) - set(properties):
            return False
        return all(_matches(v, properties[k]) for k, v in value.items() if k in properties)
    if isinstance(value, list) and "items" in schema:
        return all(_matches(v, schema["items"]) for v in value)
    return True


def _parse_answer(text, schema):
    text = text.strip()
    if text.startswith("```"):
        text = text.partition("\n")[2].rsplit("```", 1)[0]
    try:
        answer = json.loads(text)
    except (ValueError, RecursionError):
        raise _Failed("bad_response") from None
    if not isinstance(answer, dict) or not _matches(answer, schema):
        raise _Failed("schema_mismatch")
    return answer


def _json_body(response):
    if response.status != 200:
        raise _Failed(f"http_{response.status}")
    try:
        data = json.loads(response.body)
    except (ValueError, RecursionError):
        raise _Failed("bad_response") from None
    if not isinstance(data, dict):
        raise _Failed("bad_response")
    return data


def _results(route, data, limit):
    try:
        found = [{"url": str(item["url"]), "title": str(item.get("title") or ""),
                  "snippet": str(item.get("content") or "")}
                 for item in data["results"] if item.get("url")]
    except (KeyError, TypeError, AttributeError):
        raise _Failed("bad_response") from None
    return {"route": route, "results": found[:limit]}


def searxng_search_url(query, config=Config()):
    """SearXNG JSON search URL with `config.searxng_engines` when set."""
    params = {"q": query, "format": "json"}
    raw = config.searxng_engines
    items = raw.split(",") if isinstance(raw, str) else (raw or ())
    engines = ",".join(part.strip() for part in items if str(part).strip())
    if engines:
        params["engines"] = engines
    return f"{config.searxng_url}?{urlencode(params)}"


# ---- routes ----

class Routes:
    def __init__(self, *, ledger, config=Config(), transport=http_send,
                 load_secret=_load_secret, resolve=resolve_host, video_reader=_video.read):
        self.ledger = ledger
        self.config = config
        self.transport = transport
        self.load_secret = load_secret
        self.resolve = resolve
        self.video_reader = video_reader
        self.last_route = None  # (route, model) of the last successful complete()

    def _first(self, chain):
        reasons = {}
        for name, attempt in chain:
            try:
                return attempt()
            except (_Failed, TransportError) as e:
                reasons[name] = str(e)
        raise RouteDeferred(reasons)

    def _key(self, name):
        key = self.load_secret(name)
        if not key:
            raise _Failed(f"missing_key:{name}")
        return key

    def _call(self, method, url, headers=None, body=None, ip=None, timeout=None):
        return self.transport(method, url, headers or {}, body, ip,
                              timeout or self.config.api_timeout_s, self.config.max_response_bytes)

    def _post(self, url, headers, payload):
        return _json_body(self._call("POST", url, {"Content-Type": "application/json", **headers},
                                     json.dumps(payload).encode()))

    # search

    def search(self, query, max_results=5):
        max_results = max(1, min(max_results, 10))
        found = self._first([("searxng", lambda: self._searxng(query, max_results)),
                             ("tavily", lambda: self._tavily(query, max_results))])
        if found["route"] == "searxng" and not found["results"]:
            try:
                return self._tavily(query, max_results)
            except (_Failed, TransportError):
                return found
        return found

    def _searxng(self, query, limit):
        self.ledger.reserve("searxng", requests_per_day=self.config.searxng_requests_per_day)
        url = searxng_search_url(query, self.config)
        data = _json_body(self._call("GET", url))
        found = _results("searxng", data, limit)
        if not found["results"] and data.get("unresponsive_engines"):
            raise _Failed("engines_unresponsive")
        return found

    def _tavily(self, query, limit):
        key = self._key("TAVILY_API_KEY")
        self.ledger.reserve(
            "tavily", requests_per_day=self.config.tavily_requests_per_day, credits=1,
            credits_per_month=min(self.config.tavily_credits_per_month, TAVILY_FREE_CREDITS_PER_MONTH))
        # basic costs one credit; auto_parameters could silently upgrade the depth to two.
        data = self._post(TAVILY_URL, {"Authorization": f"Bearer {key}"}, {
            "query": query, "max_results": limit, "search_depth": "basic", "auto_parameters": False})
        return _results("tavily", data, limit)

    # fetch

    def fetch(self, url, *, exact=False):
        """Text of a public page. UnsafeURL is final: such a URL is never forwarded.

        `exact` never falls back to Jina, whose copy is re-rendered and is a 200 even when the
        page itself failed."""
        try:
            target = public_target(url, self.resolve)
        except _Failed as e:
            raise RouteDeferred({"direct": str(e)}) from None
        chain = [("direct", lambda: self._direct(*target))]
        if not exact:
            chain.append(("jina", lambda: self._jina(target[0])))
        return self._first(chain)

    def _page(self, route, url, response):
        if response.status != 200:
            raise _Failed(f"http_{response.status}")
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise _Failed("encoded_body")
        content_type, _, parameters = response.headers.get("content-type", "").partition(";")
        content_type = content_type.strip().lower()
        if not content_type.startswith(_TEXT_TYPES):
            raise _Failed("not_text")
        charset = parameters.partition("charset=")[2].split(";")[0].strip(' "') or "utf-8"
        try:
            charset = codecs.lookup(charset).name
        except (LookupError, ValueError):
            charset = "utf-8"
        # The server names the decoder: only ordinary text encodings are taken from it.
        text = response.body.decode(charset if charset in _CHARSETS else "utf-8", "replace")
        return {"route": route, "url": url, "content_type": content_type, "text": text}

    def _direct(self, url, ip):
        self.ledger.reserve("direct", requests_per_day=self.config.direct_requests_per_day)
        deadline = time.monotonic() + self.config.fetch_timeout_s
        for _ in range(self.config.max_redirects + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise _Failed("timeout")
            response = self._call("GET", url, ip=ip, timeout=remaining)
            if response.status not in _REDIRECTS:
                return self._page("direct", url, response)
            location = response.headers.get("location")
            if not location:
                raise _Failed(f"http_{response.status}")
            try:
                url = urljoin(url, location)
            except ValueError:
                raise UnsafeURL("unparseable URL") from None
            url, ip = public_target(url, self.resolve)
        raise _Failed("too_many_redirects")

    def _jina(self, url):
        self.ledger.reserve("jina", requests_per_day=self.config.jina_requests_per_day)
        response = self._call("GET", JINA_URL + url, timeout=self.config.fetch_timeout_s)
        return self._page("jina", url, response)

    # video

    def video(self, video_id):
        return self._first([("youtube", lambda: self._youtube(video_id))])

    def _youtube(self, video_id):
        self.ledger.reserve("youtube", requests_per_day=self.config.youtube_requests_per_day)
        try:
            return self.video_reader(video_id)
        except _video.Failed as e:
            raise _Failed(str(e)) from None

    # text

    def complete(self, prompt, schema):
        _check_schema(schema, root=True)
        message = (f"{prompt}\n\nReply with one JSON object matching this JSON Schema and "
                   f"nothing else:\n{json.dumps(schema)}")
        return self._first([("gemini", lambda: self._gemini(message, schema)),
                            ("openrouter", lambda: self._openrouter(message, schema))])

    def _text_call(self, route, model, key_name, message, requests_per_day, tokens_per_day, send):
        if model not in ALLOWED_MODELS[route]:
            raise _Failed("model_not_allowed")
        key = self._key(key_name)
        size = len(message.encode("utf-8", "replace"))
        if size > self.config.max_prompt_bytes:
            raise _Failed("prompt_too_large")
        reserved = size + self.config.max_output_tokens  # a token is at least one byte
        self.ledger.reserve(route, requests_per_day=requests_per_day, tokens=reserved,
                            tokens_per_day=tokens_per_day)
        text, used = send(key)
        if type(used) is int and used > 0:
            self.ledger.settle(route, reserved, used)
        return text

    def _gemini(self, message, schema):
        model = self.config.gemini_model

        def send(key):
            data = self._post(GEMINI_URL, {"x-goog-api-key": key}, {
                "model": model, "input": message, "store": False,
                "generation_config": {"max_output_tokens": self.config.max_output_tokens}})
            try:
                text = "".join(item["text"] for step in data["steps"] if step.get("type") == "model_output"
                               for item in step.get("content", []) if item.get("type") == "text")
                return text, (data.get("usage") or {}).get("total_tokens")
            except (KeyError, TypeError, AttributeError):
                raise _Failed("bad_response") from None

        answer = _parse_answer(self._text_call(
            "gemini", model, "GEMINI_API_KEY", message, self.config.gemini_requests_per_day,
            self.config.gemini_tokens_per_day, send), schema)
        self.last_route = ("gemini", model)
        return answer

    def _openrouter(self, message, schema):
        model = self.config.openrouter_model

        def send(key):
            data = self._post(OPENROUTER_URL, {"Authorization": f"Bearer {key}"}, {
                "model": model, "messages": [{"role": "user", "content": message}],
                "max_tokens": self.config.max_output_tokens,
                "provider": {"max_price": {"prompt": 0, "completion": 0}}})
            try:
                text = data["choices"][0]["message"]["content"]
                if not isinstance(text, str):
                    raise _Failed("bad_response")
                return text, (data.get("usage") or {}).get("total_tokens")
            except (KeyError, IndexError, TypeError, AttributeError):
                raise _Failed("bad_response") from None

        answer = _parse_answer(self._text_call(
            "openrouter", model, "OPENROUTER_API_KEY", message,
            min(self.config.openrouter_requests_per_day, OPENROUTER_FREE_REQUESTS_PER_DAY),
            self.config.openrouter_tokens_per_day, send), schema)
        self.last_route = ("openrouter", model)
        return answer
