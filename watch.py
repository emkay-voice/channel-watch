"""Keeps an eye on every channel and station of Emkay's television and radio sources.

    python watch.py            asks them all, writes state.json and REPORT.md
    python watch.py --issues   also opens an issue for one that has been away for three nights, and closes it when it is back

The sources are the packages Klondike knows as "TV Source Plugin" and "Radio Source Plugin", so a new one is found by itself. They
are asked for their channels the way ovos-media-provider-tv and -radio do it; nothing about a channel is written here.

iptv-org's list (https://github.com/iptv-org/iptv) is used as a tip: when an address of ours is dead, or theirs is another,
the issue says which addresses they have on the same sender's own domain. They are never put in by themselves.
"""
import datetime
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

HERE = Path(__file__).resolve().parent
KLONDIKE = "https://emkay.ai/klondike/skills.json"
IPTV = "https://iptv-org.github.io/api/streams.json"
APP = "https://app.emkay.ai"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; emkay channel-watch; +https://github.com/emkay-voice/channel-watch)", "Origin": APP}
GROUPS = {"TV Source Plugin": "ovos.tv.provider", "Radio Source Plugin": "ovos.radio.provider"}
#: asked in turn: a source can have channels for some countries only
COUNTRIES = ("US", "DK", "SE", "NO", "DE", "AT", "CH", "GB", "IE", "NL", "BE", "FR", "ES", "IT", "PT", "BR", "AU", "NZ", "CA")
#: nights away before it is said
NIGHTS = 3
LABEL = "channel away"


def ask(address, size=60000, seconds=20):
    """(status, what it says, its headers, where it ended). A status of 0: no answer."""
    try:
        with urllib.request.urlopen(urllib.request.Request(address, headers=AGENT), timeout=seconds) as r:
            return r.status, r.read(size), r.headers, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, b"", e.headers, address
    except Exception as e:  # noqa: BLE001 - no answer, whatever the reason
        return 0, str(e).encode(), {}, address


def packages():
    status, said, _, _ = ask(KLONDIKE, size=-1, seconds=60)
    if status != 200:
        sys.exit(f"Klondike doesn't answer ({status})")
    return sorted({s["package_name"] for s in json.loads(said) if s.get("component_type") in GROUPS and s.get("package_name")})


def channels():
    """{"tv/dr/dr1": {"name", "url", "kind", "site", "countries"}} of all installed sources."""
    out = {}

    def broken(id_, name, why):
        out.setdefault(id_, {"name": name, "url": "", "kind": "broken", "site": "", "countries": [], "why": why})

    for group in GROUPS.values():
        what = group.split(".")[1]
        for entry in importlib.metadata.entry_points(group=group):
            id_ = f"{what}/{entry.name}"
            try:
                source = entry.load()()
            except Exception as e:  # noqa: BLE001 - one broken source must not stop the others
                broken(id_, entry.name, f"doesn't load: {e}")
                continue
            for country in COUNTRIES:
                try:
                    found = source.channels("en-US", country) if what == "tv" else source.stations("en-US", country)
                except Exception as e:  # noqa: BLE001
                    broken(id_, entry.name, f"can't say its channels: {e}")
                    break
                for c in found:
                    kind = getattr(c, "kind", "radio")
                    if kind != "films":        # those are files, looked after by the source itself
                        out.setdefault(f"{id_}/{c.id}", {"name": c.name, "url": c.url, "kind": kind, "site": c.site, "countries": []})["countries"].append(country)
    return out


def look(c):
    """("ok" | "away" | "blocked", what we saw)."""
    if c["kind"] == "broken":
        return "away", c["why"]
    status, said, headers, at = ask(c["url"])
    here_only = len(c["countries"]) < len(COUNTRIES)
    if status in (401, 403, 429, 451) and (here_only or c["kind"] == "player"):
        # says nothing about the channel: the machine that asks stands in another country, or looks like a robot
        return "blocked", f"HTTP {status}"
    if status != 200:
        return "away", f"HTTP {status}" if status else f"no answer: {said.decode('utf-8', 'replace')[:80]}"
    if c["kind"] == "player":
        return "ok", "its page answers"
    if b"#EXTM3U" not in said:
        kind = headers.get("Content-Type", "")
        good = c["kind"] == "radio" and re.match(r"audio/|application/(ogg|octet-stream)", kind)
        return ("ok", kind) if good else ("away", f"no stream, but {kind or 'nothing'}")
    text = said.decode("utf-8", "replace")
    sizes = [int(x) for x in re.findall(r"RESOLUTION=\d+x(\d+)", text)]
    if "#EXT-X-STREAM-INF" in text:
        first = next((line for line in text.splitlines() if line and not line.startswith("#")), "")
        status, said, headers, _ = ask(urljoin(at, first))
        text = said.decode("utf-8", "replace")
        if status != 200:
            return "blocked" if here_only and status in (403, 451) else "away", f"its picture: HTTP {status}"
    if "#EXTINF" not in text:
        return "away", "the list is empty"
    if c["kind"] == "stream" and headers.get("Access-Control-Allow-Origin") not in ("*", APP):
        return "away", "a browser may not read it any more"
    return "ok", f"{max(sizes)}p" if sizes else "a stream"


def domain(address):
    """The last two parts of its host; three for co.uk and the like."""
    parts = (urlparse(address).hostname or "").split(".")
    return ".".join(parts[-3:] if len(parts) > 2 and len(parts[-2]) <= 3 and len(parts[-1]) == 2 else parts[-2:])


def bare(address):
    return address.split("?")[0].rstrip("/")


def tips(c, streams, by_address):
    """What iptv-org has for the same channel: (their id, whether they still have our address, others on the same or the sender's domain)."""
    id_ = c.get("iptv") or by_address.get(bare(c["url"]))
    theirs = [s["url"] for s in streams if id_ and s.get("channel") == id_]
    own = {domain(c["url"]), domain(c["site"])} - {""}
    others = {u for u in theirs if bare(u) != bare(c["url"]) and u.startswith("https") and domain(u) in own}
    return id_, any(bare(u) == bare(c["url"]) for u in theirs), sorted(others)


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def issues(state):
    """One issue for each channel that is away."""
    for id_, c in state.items():
        if c["nights"] >= NIGHTS and not c["issue"]:
            theirs = "" if not c["iptv"] else f"- In iptv-org's list: our address is {'still' if c['listed'] else 'not'} there\n"
            theirs += "".join(f"- They also have, on the same sender's domain: {u}\n" for u in c["others"])
            body = (f"**{c['name']}** (`{id_}`) hasn't answered for {c['nights']} nights: {c['saw']}.\n\n"
                    f"- Our address: {c['url'] or '–'}\n- Its own page: {c['site'] or '–'}\n{theirs}\n"
                    "Look at its own page before using another address, and read the terms again if the sender has moved. "
                    "This closes by itself when the channel is back.")
            c["issue"] = int(gh("issue", "create", "--title", f"{c['name']} is away", "--label", LABEL, "--body", body).strip().rsplit("/", 1)[1])
        elif c["now"] == "ok" and c["issue"]:
            gh("issue", "close", str(c["issue"]), "--comment", f"It is back: {c['saw']}.")
            c["issue"] = None


def report(state, day):
    marks = {"ok": "✅", "blocked": "🌍", "away": "❌"}
    out = [f"# Channels and stations, {day}", "", "✅ sends · 🌍 can't be asked from here · ❌ away", "",
           "| | Channel | Source | Saw | iptv-org |", "|---|---|---|---|---|"]
    for id_, c in sorted(state.items(), key=lambda x: (x[1]["now"] != "away", x[1]["now"] != "blocked", x[0])):
        theirs = "" if not c["iptv"] else "same address" if c["listed"] else "**another address**" if c["others"] else "not there now"
        saw = c["saw"].replace("|", "/").replace("\n", " ") + (f", {c['nights']} nights" if c["nights"] else "")
        out.append(f"| {marks[c['now']]} | {c['name']} | {'/'.join(id_.split('/')[:2])} | {saw} | {theirs} |")
    return "\n".join(out) + "\n"


def nights(old, now):
    """How many nights in a row it has been away. A night it couldn't be asked counts for nothing."""
    return old.get("nights", 0) + 1 if now == "away" else old.get("nights", 0) if now == "blocked" else 0


def main():
    if "--here" not in sys.argv:        # --here: only what is installed already
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "--pre", *packages()], check=True)
        os.execv(sys.executable, [sys.executable, __file__, "--here", *sys.argv[1:]])
    os.environ["XDG_CONFIG_HOME"] = os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
    file = HERE / "state.json"
    before = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    found = channels()
    if not found:
        sys.exit("no channels at all: something is wrong here, not with them")
    with ThreadPoolExecutor(16) as pool:
        seen = dict(zip(found, pool.map(look, found.values())))
    again = [i for i, (now, _) in seen.items() if now == "away"]        # a hiccup is no news
    with ThreadPoolExecutor(4) as pool:
        seen.update(zip(again, pool.map(look, [found[i] for i in again])))
    if sum(now == "away" for now, _ in seen.values()) > len(seen) / 2:
        sys.exit("more than half are away: that is the net here, not the channels")
    status, said, _, _ = ask(IPTV, size=-1, seconds=60)
    streams = json.loads(said) if status == 200 else []
    by_address = {bare(s["url"]): s["channel"] for s in streams if s.get("channel")}
    state = {}
    for id_, c in found.items():
        old, (now, saw) = before.get(id_, {}), seen[id_]
        iptv, listed, others = tips({**c, "iptv": old.get("iptv")}, streams, by_address)
        state[id_] = {"name": c["name"], "url": c["url"], "site": c["site"], "now": now, "saw": saw, "nights": nights(old, now),
                      "iptv": iptv, "listed": listed, "others": others, "issue": old.get("issue")}
    if "--issues" in sys.argv:
        for id_ in set(before) - set(state):        # taken out of its source: nothing to wait for
            if before[id_].get("issue"):
                gh("issue", "close", str(before[id_]["issue"]), "--comment", "It isn't in its source any more.")
        issues(state)
    file.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    text = report(state, datetime.date.today().isoformat())
    (HERE / "REPORT.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
