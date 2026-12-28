import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import watch  # noqa: E402

LIVE = b"#EXTM3U\n#EXTINF:6,\na.ts\n"
OPEN = {"Access-Control-Allow-Origin": "*"}
TV = {"name": "One", "url": "https://live.one.example/a.m3u8", "kind": "stream", "site": "https://www.one.example", "countries": list(watch.COUNTRIES)}


@pytest.fixture
def net(monkeypatch):
    answers = {}
    monkeypatch.setattr(watch, "ask", lambda address, **more: (*answers.get(address, (404, b"", {})), address))
    return answers


def test_a_channel_that_sends(net):
    net[TV["url"]] = (200, b"#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=1280x720\nhd/a.m3u8\n", OPEN)
    net["https://live.one.example/hd/a.m3u8"] = (200, LIVE, OPEN)
    assert watch.look(TV) == ("ok", "720p")
    net["https://live.one.example/hd/a.m3u8"] = (404, b"", {})
    assert watch.look(TV) == ("away", "its picture: HTTP 404")


def test_what_a_browser_may_not_read_is_away(net):
    net[TV["url"]] = (200, LIVE, {})
    assert watch.look(TV)[0] == "away"
    assert watch.look({**TV, "kind": "radio"})[0] == "ok"


def test_a_page_instead_of_a_stream_is_away(net):
    net[TV["url"]] = (200, b"<html>", {"Content-Type": "text/html"})
    assert watch.look(TV)[0] == watch.look({**TV, "kind": "radio"})[0] == "away"
    net[TV["url"]] = (200, b"\xff\xfb", {"Content-Type": "audio/mpeg"})
    assert watch.look({**TV, "kind": "radio"})[0] == "ok"


def test_only_for_one_country_is_not_away(net):
    net[TV["url"]] = (403, b"", {})
    assert watch.look({**TV, "countries": ["DK"]})[0] == "blocked" and watch.look(TV)[0] == "away"


def test_nights():
    assert watch.nights({"nights": 2}, "away") == 3 and watch.nights({}, "away") == 1
    assert watch.nights({"nights": 2}, "blocked") == 2 and watch.nights({"nights": 2}, "ok") == 0


def test_iptv_org_is_a_tip_from_the_senders_own_domain_only():
    streams = [{"channel": "One.dk", "url": u} for u in (TV["url"] + "?x=1", "https://new.one.example/b.m3u8", "https://pirate.example/one.m3u8")]
    by_address = {watch.bare(s["url"]): s["channel"] for s in streams}
    assert watch.tips(TV, streams, by_address) == ("One.dk", True, ["https://new.one.example/b.m3u8"])
    # our address is gone from their list: what we knew before finds the channel
    assert watch.tips({**TV, "iptv": "One.dk"}, streams[1:], {}) == ("One.dk", False, ["https://new.one.example/b.m3u8"])
    assert watch.tips(TV, [], {}) == (None, False, [])


def test_an_issue_after_three_nights_and_closed_when_it_is_back(monkeypatch):
    said = []
    monkeypatch.setattr(watch, "gh", lambda *a: said.append(a) or "https://github.com/x/y/issues/7\n")
    c = {"name": "One", "url": "u", "site": "s", "now": "away", "saw": "HTTP 404", "nights": 2, "iptv": None, "listed": False, "others": [], "issue": None}
    watch.issues({"tv/x/one": c})
    assert not said
    c["nights"] = 3
    watch.issues({"tv/x/one": c})
    watch.issues({"tv/x/one": c})
    assert c["issue"] == 7 and len(said) == 1
    c.update(now="blocked")
    watch.issues({"tv/x/one": c})
    assert c["issue"] == 7
    c.update(now="ok", nights=0)
    watch.issues({"tv/x/one": c})
    assert c["issue"] is None and said[1][:3] == ("issue", "close", "7")


def test_the_report(monkeypatch):
    c = {"name": "One", "now": "away", "saw": "HTTP 404", "nights": 1, "iptv": "One.dk", "listed": False, "others": ["https://new.one.example/b.m3u8"]}
    assert "| ❌ | One | tv/x | HTTP 404, 1 nights | **another address** |" in watch.report({"tv/x/one": c}, "2026-12-28")
