import json
import sys
from email.utils import formatdate
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))
import notifier as n

CFG = yaml.safe_load((n.ROOT / "config.yaml").read_text("utf-8"))
SRC = [{"name": "A", "url": "https://a.test/feed"}]


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>https://a.test/{s}</link><pubDate>{formatdate(ts)}</pubDate>"
        f"<description>{'概要' * 50}</description></item>" for t, s, ts in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


class Resp:
    def __init__(self, content=b"", status=200, data=None):
        self.content, self.status_code, self._d = content, status, data or {}
        self.ok, self.text = status < 400, ""

    def json(self):
        return self._d

    def raise_for_status(self):
        if not self.ok:
            raise n.requests.HTTPError(str(self.status_code))


@pytest.fixture
def web(monkeypatch, tmp_path):
    w = {"feed": b"", "get": 200, "discord": [200], "sent": [], "gemini": None}

    def post(url, json=None, **k):
        if "googleapis" in url:
            return w["gemini"]
        code = w["discord"].pop(0) if len(w["discord"]) > 1 else w["discord"][0]
        if code < 400:
            w["sent"].append(json)
        return Resp(status=code, data={"retry_after": 0})

    monkeypatch.setattr(n.requests, "get", lambda *a, **k: Resp(w["feed"], w["get"]))
    monkeypatch.setattr(n.requests, "post", post)
    monkeypatch.setattr(n.time, "sleep", lambda s: None)
    monkeypatch.setattr(n, "STATE", tmp_path / "state" / "seen.json")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.test/hook")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return w


def titles(w):
    return [e["title"] for m in w["sent"] for e in m.get("embeds", [])]


def test_first_run_then_only_new_and_relevant(web):
    now = n.time.time()
    old = ("DB移行の話", "1", now)
    web["feed"] = rss(old)
    assert n.run(SRC, CFG) == 0
    assert titles(web) == [] and "監視を開始" in web["sent"][0]["content"]
    web["feed"] = rss(("CI高速化", "2", now), ("social event", "3", now), ("古いDBの話", "4", now - 90 * 86400), old)
    n.run(SRC, CFG)
    assert titles(web) == ["CI高速化"]
    n.run(SRC, CFG)
    assert titles(web) == ["CI高速化"]


def test_failed_send_is_retried_next_time(web):
    now = n.time.time()
    web["feed"] = rss(("x", "1", now))
    n.run(SRC, CFG)
    web["feed"] = rss(("MySQL tips", "2", now), ("x", "1", now))
    web["discord"] = [500]
    assert n.run(SRC, CFG) == 1
    web["discord"] = [429, 200]
    assert n.run(SRC, CFG) == 0
    assert titles(web) == ["MySQL tips"]


def test_llm_verdict_and_fallback(web, monkeypatch):
    now = n.time.time()
    web["feed"] = rss(("x", "1", now))
    n.run(SRC, CFG)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    out = [{"id": 0, "topics": ["データベース"], "score": 5, "summary": "要約"},
           {"id": 1, "topics": ["テスト"], "score": 1, "summary": "レポート"}]
    web["gemini"] = Resp(data={"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]})
    web["feed"] = rss(("記事2", "2", now), ("テスト勉強会レポート", "3", now), ("x", "1", now))
    n.run(SRC, CFG)
    assert titles(web) == ["記事2"]
    web["gemini"] = Resp(status=429)
    web["feed"] = rss(("テスト戦略", "4", now), ("x", "1", now))
    n.run(SRC, CFG)
    assert titles(web)[-1] == "テスト戦略"


def test_alert_once_after_three_failures(web):
    web["get"] = 403
    for _ in range(5):
        n.run(SRC, CFG)
    assert len(web["sent"]) == 1 and "3回連続" in web["sent"][0]["content"]


def test_html_source():
    page = """<a href="/research">R</a><a href="/engineering/a"><h3>Title A</h3><p>Nov 1</p></a>
      <a href="/research/b">B post</a><a href="https://evil.test/engineering/c">C</a>"""
    src = next(s for s in yaml.safe_load((n.ROOT / "sources.yaml").read_text("utf-8"))["sources"] if s["name"] == "Anthropic")
    got = n.parse_html(page, src["url"], src["link_pattern"])
    assert [(i["url"], i["title"]) for i in got] == [
        ("https://www.anthropic.com/engineering/a", "Title A"), ("https://www.anthropic.com/research/b", "B post")]


def test_category_filters():
    i = {"url": "https://a/x", "tags": ["Engineering"]}
    assert n.wanted(i, {"categories": ["engineering"]})
    assert not n.wanted(i, {"exclude_categories": ["Engineering"]})
    assert not n.wanted(i, {"url_contains": "/blog/"})


def test_test_mode_sends_without_touching_state(web):
    web["feed"] = rss(("social event", "1", n.time.time()))
    assert n.test(SRC, CFG) == 0
    assert titles(web) == ["social event"] and not n.STATE.exists()
