"""Zero-spend search, fetch and text routes, against doubles only: no network, no service,
no provider call. The autouse fixture makes any real connect or DNS lookup fail the test.
    python3 -m pytest tests/test_routes.py -q"""
import json
import socket
import threading
import time
from pathlib import Path

import pytest

from itv import routes as r

FIXTURES = Path(__file__).parent / "fixtures" / "itv_routes"
SCHEMA = {"type": "object", "required": ["disposition", "reason"], "additionalProperties": False,
          "properties": {"disposition": {"type": "string", "enum": ["shortlist", "compare", "defer", "no_action"]},
                         "reason": {"type": "string"}}}
KEYS = {"TAVILY_API_KEY": "tvly-secret", "GEMINI_API_KEY": "gm-secret", "OPENROUTER_API_KEY": "or-secret"}
SEARXNG = "http://127.0.0.1:8888/search"
TAVILY = "https://api.tavily.com/search"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/interactions"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
JINA = "https://r.jina.ai/"
PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError(f"real network access attempted: {args}")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def fixture(name):
    return r.Response(200, {"content-type": "application/json"}, (FIXTURES / f"{name}.json").read_bytes())


def reply(status=200, body=b"", content_type="text/html; charset=utf-8", **headers):
    return r.Response(status, {"content-type": content_type, **headers}, body)


class Transport:
    """Answers by URL prefix. A value may be a Response, an exception, or a list used in order."""

    def __init__(self):
        self.table = {}
        self.calls = []

    def on(self, prefix, *answers):
        self.table[prefix] = list(answers)
        return self

    def __call__(self, method, url, headers, body, ip, timeout, max_bytes):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body,
                           "ip": ip, "timeout": timeout, "max_bytes": max_bytes})
        for prefix in sorted(self.table, key=len, reverse=True):
            if url.startswith(prefix):
                answers = self.table[prefix]
                answer = answers.pop(0) if len(answers) > 1 else answers[0]
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise AssertionError(f"unexpected call {url}")

    def urls(self):
        return [c["url"] for c in self.calls]


def resolver(**hosts):
    def resolve(host):
        if host in hosts:
            return hosts[host]
        try:
            socket.inet_pton(socket.AF_INET6 if ":" in host else socket.AF_INET, host)
            return [host]
        except OSError:
            return [PUBLIC_IP]
    return resolve


def build(tmp_path, transport, keys=KEYS, clock=lambda: 1_797_330_000.0, resolve=None, **config):
    return r.Routes(ledger=r.Ledger(tmp_path / "usage.json", clock=clock), transport=transport,
                    load_secret=keys.get, resolve=resolve or resolver(), config=r.Config(**config))


def usage(tmp_path, route):
    data = json.loads((tmp_path / "usage.json").read_text())
    return next(v for k, v in data.items() if k.startswith(route + "|day|"))


# ---- search ----

def test_search_uses_searxng_first(tmp_path):
    t = Transport().on(SEARXNG, fixture("searxng"))
    out = build(tmp_path, t).search("graphify token savings", max_results=1)
    assert out == {"route": "searxng", "results": [{
        "url": "https://github.com/example/graphify", "title": "example/graphify",
        "snippet": "Knowledge graph for coding agents."}]}
    assert "format=json" in t.urls()[0] and "graphify" in t.urls()[0]
    assert len(t.calls) == 1


@pytest.mark.parametrize("failure", [
    reply(503), r.TransportError("timeout"), reply(200, b"<html>", "text/html"),
    reply(302, location="http://127.0.0.1/x"),
    reply(200, b'{"results": [], "unresponsive_engines": [["google", "CAPTCHA"]]}', "application/json"),
])
def test_search_falls_back_to_tavily_once(tmp_path, failure):
    t = Transport().on(SEARXNG, failure).on(TAVILY, fixture("tavily"))
    out = build(tmp_path, t).search("q")
    assert out["route"] == "tavily" and out["results"][0]["url"] == "https://example.org/docs"
    call = t.calls[-1]
    assert call["headers"]["Authorization"] == "Bearer tvly-secret"
    payload = json.loads(call["body"])
    assert payload["search_depth"] == "basic" and payload["auto_parameters"] is False
    assert len(t.calls) == 2


def test_search_without_tavily_key_names_the_reason(tmp_path):
    t = Transport().on(SEARXNG, reply(503))
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, keys={}).search("q")
    assert e.value.reasons == {"searxng": "http_503", "tavily": "missing_key:TAVILY_API_KEY"}
    assert len(t.calls) == 1


def test_tavily_credit_cap_defers(tmp_path):
    t = Transport().on(SEARXNG, reply(503)).on(TAVILY, fixture("tavily"))
    routes = build(tmp_path, t, tavily_credits_per_month=2)
    routes.search("a")
    routes.search("b")
    with pytest.raises(r.RouteDeferred) as e:
        routes.search("c")
    assert e.value.reasons["tavily"] == "cap:credits"
    assert t.urls().count(TAVILY) == 2


def test_search_request_cap(tmp_path):
    t = Transport().on(SEARXNG, fixture("searxng"))
    routes = build(tmp_path, t, keys={}, searxng_requests_per_day=1)
    routes.search("a")
    with pytest.raises(r.RouteDeferred) as e:
        routes.search("b")
    assert e.value.reasons["searxng"] == "cap:requests"
    assert len(t.calls) == 1


# ---- text ----

def test_complete_uses_primary_without_tools(tmp_path):
    t = Transport().on(GEMINI, fixture("gemini"))
    routes = build(tmp_path, t)
    assert routes.complete("assess this", SCHEMA) == {"disposition": "defer", "reason": "unverified"}
    assert routes.last_route == ("gemini", "gemini-3.5-flash-lite")
    call = t.calls[0]
    payload = json.loads(call["body"])
    assert payload["model"] == "gemini-3.5-flash-lite" and payload["store"] is False
    assert payload["generation_config"]["max_output_tokens"] > 0
    assert "tools" not in payload and "assess this" in payload["input"]
    assert call["headers"]["x-goog-api-key"] == "gm-secret" and "gm-secret" not in call["url"]
    assert usage(tmp_path, "gemini") == {"requests": 1, "tokens": 120, "credits": 0}


@pytest.mark.parametrize("failure,reason", [
    (reply(429), "http_429"),
    (r.TransportError("timeout"), "timeout"),
    (reply(200, b'{"steps": []}', "application/json"), "bad_response"),
    (reply(200, json.dumps({"steps": [{"type": "model_output", "content": [
        {"type": "text", "text": '{"disposition": "buy"}'}]}]}).encode(), "application/json"), "schema_mismatch"),
])
def test_complete_fails_over_once_to_openrouter_free(tmp_path, failure, reason):
    t = Transport().on(GEMINI, failure).on(OPENROUTER, fixture("openrouter"))
    routes = build(tmp_path, t)
    assert routes.complete("p", SCHEMA) == {"disposition": "compare", "reason": "overlap"}
    payload = json.loads(t.calls[-1]["body"])
    assert payload["model"].endswith(":free") and "tools" not in payload and "models" not in payload
    assert payload["provider"]["max_price"] == {"prompt": 0, "completion": 0}
    assert payload["max_tokens"] > 0
    assert routes.last_route[0] == "openrouter" and len(t.calls) == 2
    assert usage(tmp_path, "gemini")["requests"] == 1, reason


def test_ambiguous_provider_call_is_still_counted(tmp_path):
    t = Transport().on(GEMINI, r.TransportError("timeout")).on(OPENROUTER, r.TransportError("connection_error"))
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).complete("p", SCHEMA)
    assert e.value.reasons == {"gemini": "timeout", "openrouter": "connection_error"}
    for name in ("gemini", "openrouter"):
        used = usage(tmp_path, name)
        assert used["requests"] == 1 and used["tokens"] >= 2048  # the reservation stands
    assert len(t.calls) == 2


def test_both_exhausted_defers_and_never_uses_a_metered_route(tmp_path):
    t = Transport().on(GEMINI, fixture("gemini")).on(OPENROUTER, fixture("openrouter"))
    routes = build(tmp_path, t, gemini_requests_per_day=1, openrouter_requests_per_day=1)
    routes.complete("a", SCHEMA)
    routes.complete("b", SCHEMA)
    with pytest.raises(r.RouteDeferred) as e:
        routes.complete("c", SCHEMA)
    assert e.value.reasons == {"gemini": "cap:requests", "openrouter": "cap:requests"}
    assert t.urls() == [GEMINI, OPENROUTER]


def test_openrouter_free_cap_cannot_be_raised_above_50(tmp_path, monkeypatch):
    monkeypatch.setattr(r.os, "fsync", lambda fd: None)  # 50 ledger writes on a spinning disk
    t = Transport().on(OPENROUTER, fixture("openrouter"))
    routes = build(tmp_path, t, keys={"OPENROUTER_API_KEY": "k"}, openrouter_requests_per_day=999,
                   openrouter_tokens_per_day=10_000_000)
    for _ in range(50):
        routes.complete("p", SCHEMA)
    with pytest.raises(r.RouteDeferred):
        routes.complete("p", SCHEMA)
    assert len(t.calls) == 50


def test_token_cap_defers_before_sending(tmp_path):
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, gemini_tokens_per_day=100, openrouter_tokens_per_day=100).complete("p", SCHEMA)
    assert set(e.value.reasons.values()) == {"cap:tokens"} and not t.calls


def test_oversized_prompt_is_not_sent(tmp_path):
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, max_prompt_bytes=100).complete("x" * 101, SCHEMA)
    assert set(e.value.reasons.values()) == {"prompt_too_large"} and not t.calls


@pytest.mark.parametrize("config", [
    {"gemini_model": "gemini-3.8-pro", "openrouter_model": "openai/gpt-oss-120b"},
    {"gemini_model": "other", "openrouter_model": "vendor/unlisted:free"},
])
def test_only_allowlisted_models_are_called(tmp_path, config):
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, **config).complete("p", SCHEMA)
    assert e.value.reasons == {"gemini": "model_not_allowed", "openrouter": "model_not_allowed"}
    assert not t.calls


def test_every_allowlisted_openrouter_model_is_free():
    assert r.ALLOWED_MODELS["openrouter"]
    assert all(m.endswith(":free") for m in r.ALLOWED_MODELS["openrouter"])


def test_missing_keys_disable_text_routes_by_name(tmp_path):
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, keys={}).complete("p", SCHEMA)
    assert e.value.reasons == {"gemini": "missing_key:GEMINI_API_KEY",
                               "openrouter": "missing_key:OPENROUTER_API_KEY"}
    assert not t.calls


def test_errors_never_carry_keys_or_bodies(tmp_path):
    t = Transport().on(GEMINI, reply(401, b"gm-secret")).on(OPENROUTER, reply(401, b"or-secret"))
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).complete("p", SCHEMA)
    assert "secret" not in str(e.value) + repr(e.value.reasons)


def test_unsupported_schema_keyword_is_refused_not_ignored(tmp_path):
    with pytest.raises(ValueError):
        build(tmp_path, Transport()).complete("p", {"type": "string", "pattern": "a+"})


@pytest.mark.parametrize("schema", [
    {"type": "object", "properties": {"n": {"type": "int"}}},
    {"type": "array", "items": {"type": "string"}},
])
def test_unknown_type_and_non_object_root_schema_are_refused(tmp_path, schema):
    t = Transport()
    with pytest.raises(ValueError):
        build(tmp_path, t).complete("p", schema)
    assert not t.calls


# ---- ledger ----

def test_caps_survive_restart_and_reset_next_day(tmp_path):
    t = Transport().on(SEARXNG, fixture("searxng"))
    now = [1_797_330_000.0]
    build(tmp_path, t, keys={}, clock=lambda: now[0], searxng_requests_per_day=1).search("a")
    again = build(tmp_path, t, keys={}, clock=lambda: now[0], searxng_requests_per_day=1)
    with pytest.raises(r.RouteDeferred):
        again.search("b")
    now[0] += 86_400
    assert again.search("c")["route"] == "searxng"


def test_unreadable_ledger_fails_closed(tmp_path):
    (tmp_path / "usage.json").write_text("{not json")
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).search("a")
    assert set(e.value.reasons.values()) == {"ledger_unreadable"} and not t.calls


# ---- public fetch ----

def test_fetch_direct(tmp_path):
    t = Transport().on("https://example.com/", reply(200, "<p>héllo</p>".encode()))
    out = build(tmp_path, t).fetch("https://example.com/a?b=1")
    assert out == {"route": "direct", "url": "https://example.com/a?b=1",
                   "content_type": "text/html", "text": "<p>héllo</p>"}
    assert t.calls[0]["ip"] == PUBLIC_IP and t.calls[0]["timeout"] > 0 and t.calls[0]["max_bytes"] > 0
    assert "Authorization" not in t.calls[0]["headers"]


def test_fetch_follows_public_redirects_revalidating_each_hop(tmp_path):
    t = (Transport().on("https://example.com/old", reply(301, location="/new"))
         .on("https://example.com/new", reply(200, b"ok", "text/plain")))
    out = build(tmp_path, t).fetch("https://example.com/old")
    assert out["url"] == "https://example.com/new" and out["text"] == "ok"


BLOCKED = ["http://127.0.0.1/", "http://localhost/", "http://10.0.0.5/", "http://192.168.1.1/",
           "http://169.254.169.254/latest/meta-data/", "http://100.123.127.134/", "http://0.0.0.0/",
           "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://[fd00::1]/", "http://[fe80::1]/",
           "http://[64:ff9b::7f00:1]/", "http://intranet.test/", "http://mixed.test/",
           "file:///etc/passwd", "ftp://example.com/", "http://user:pw@example.com/",
           "http://example.com:8888/", "http://exa mple.com/", "http://"]
HOSTS = dict(localhost=["127.0.0.1"], **{"intranet.test": ["10.1.2.3"],
                                         "mixed.test": [PUBLIC_IP, "127.0.0.1"]})


@pytest.mark.parametrize("url", BLOCKED)
def test_fetch_refuses_non_public_targets_and_sends_nothing(tmp_path, url):
    t = Transport()
    with pytest.raises(r.UnsafeURL):
        build(tmp_path, t, resolve=resolver(**HOSTS)).fetch(url)
    assert not t.calls  # not even to the Jina fallback


@pytest.mark.parametrize("target", ["http://127.0.0.1:8888/search", "http://intranet.test/x",
                                    "//localhost/x", "file:///etc/passwd"])
def test_redirect_to_private_or_loopback_is_refused(tmp_path, target):
    t = Transport().on("https://example.com/", reply(302, location=target))
    with pytest.raises(r.UnsafeURL):
        build(tmp_path, t, resolve=resolver(**HOSTS)).fetch("https://example.com/")
    assert len(t.calls) == 1


@pytest.mark.parametrize("failure", [
    reply(403), r.TransportError("timeout"), r.TransportError("too_large"),
    reply(200, b"%PDF", "application/pdf"), reply(200, b"x", **{"content-encoding": "gzip"}),
    reply(302),
])
def test_fetch_falls_back_to_keyless_jina(tmp_path, failure):
    t = (Transport().on("https://example.com/", failure)
         .on(JINA, reply(200, b"# readable", "text/plain")))
    out = build(tmp_path, t).fetch("https://example.com/p")
    assert out == {"route": "jina", "url": "https://example.com/p", "content_type": "text/plain",
                   "text": "# readable"}
    assert t.calls[-1]["url"] == JINA + "https://example.com/p"
    assert "Authorization" not in t.calls[-1]["headers"]


def test_an_exact_fetch_never_asks_jina_and_keeps_the_real_reason(tmp_path):
    t = Transport().on("https://example.com/", reply(403)).on(JINA, reply(200, b"# readable"))
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).fetch("https://example.com/p", exact=True)
    assert e.value.reasons == {"direct": "http_403"}
    assert t.urls() == ["https://example.com/p"]


def test_redirect_loop_is_bounded(tmp_path):
    t = Transport().on("https://example.com/", reply(302, location="/again")).on(JINA, reply(503))
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).fetch("https://example.com/")
    assert e.value.reasons == {"direct": "too_many_redirects", "jina": "http_503"}
    assert len(t.calls) == 7


def test_unresolvable_host_is_not_forwarded(tmp_path):
    def resolve(host):
        raise OSError("nxdomain")
    t = Transport()
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, resolve=resolve).fetch("https://nope.example/")
    assert e.value.reasons == {"direct": "dns_failure"} and not t.calls


# ---- the real transport, over an in-process socket pair ----

def pipe(chunks, delay=0.0):
    """A connect() double whose peer writes `chunks`, pausing `delay` before each."""
    seen = {}

    def connect(address, timeout=None):
        ours, theirs = socket.socketpair()
        ours.settimeout(timeout)
        seen["address"] = address
        stop = seen.setdefault("stop", threading.Event())

        def serve():
            try:
                seen["request"] = theirs.recv(65536)
                for chunk in chunks:
                    if stop.wait(delay):
                        break
                    theirs.sendall(chunk)
            except OSError:
                pass
            finally:
                theirs.close()
        threading.Thread(target=serve, daemon=True).start()
        return ours
    return connect, seen


HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n"


def send(connect, url="http://example.com/x?y=1", timeout=5.0, max_bytes=1000, **kwargs):
    return r.http_send("GET", url, {}, None, PUBLIC_IP, timeout, max_bytes, connect=connect, **kwargs)


def test_transport_connects_to_the_validated_ip_with_the_original_host():
    connect, seen = pipe([HEAD, b"hello"])
    response = send(connect)
    assert (response.status, response.body) == (200, b"hello")
    assert response.headers["content-type"] == "text/plain"
    assert seen["address"] == (PUBLIC_IP, 80)
    assert seen["request"].startswith(b"GET /x?y=1 HTTP/1.1\r\n") and b"Host: example.com\r\n" in seen["request"]


def test_transport_keeps_tls_hostname_verification_on_the_pinned_ip():
    connect, seen = pipe([HEAD, b"ok"])

    class Context:
        def wrap_socket(self, sock, server_hostname):
            seen["sni"] = server_hostname
            return sock

    assert send(connect, url="https://example.com/", ssl_context=Context()).body == b"ok"
    assert seen["address"] == (PUBLIC_IP, 443) and seen["sni"] == "example.com"


def test_transport_bounds_size():
    connect, _ = pipe([HEAD, b"x" * 600, b"x" * 600])
    with pytest.raises(r.TransportError, match="too_large"):
        send(connect)


def test_transport_bounds_total_time_even_when_bytes_trickle():
    connect, seen = pipe([HEAD] + [b"x"] * 100, delay=0.05)
    started = time.monotonic()
    with pytest.raises(r.TransportError, match="timeout"):
        send(connect, timeout=0.3)
    seen["stop"].set()
    assert time.monotonic() - started < 2  # the full trickle takes 5s


def test_transport_reports_connection_errors_without_detail():
    def connect(address, timeout=None):
        raise ConnectionRefusedError("secret detail")
    with pytest.raises(r.TransportError) as e:
        send(connect)
    assert str(e.value) == "connection_error"


def test_transport_time_bound_survives_tls_wrapping():
    """SSLContext.wrap_socket detaches the raw socket; the deadline must still reach it."""
    connect, seen = pipe([HEAD] + [b"x"] * 100, delay=0.05)

    class Context:
        def wrap_socket(self, sock, server_hostname):
            timeout = sock.gettimeout()
            wrapped = socket.socket(fileno=sock.detach())
            wrapped.settimeout(timeout)
            return wrapped

    started = time.monotonic()
    with pytest.raises(r.TransportError, match="timeout"):
        send(connect, url="https://example.com/", timeout=0.3, ssl_context=Context())
    seen["stop"].set()
    assert time.monotonic() - started < 2


def test_hostile_provider_json_is_a_bad_response(tmp_path):
    deep = reply(200, b"[" * 200_000, "application/json")
    t = Transport().on(SEARXNG, deep).on(TAVILY, deep)
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t).search("q")
    assert e.value.reasons == {"searxng": "bad_response", "tavily": "bad_response"}


def test_unencodable_url_is_refused(tmp_path):
    with pytest.raises(r.UnsafeURL):
        build(tmp_path, Transport()).fetch("https://example.com/\ud800")
