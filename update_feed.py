#!/usr/bin/env python3
"""Rebuild sermons_feed.rss with the newest MAX_ITEMS episodes from the source feed.

Keeps your existing channel header (title, artwork, categories, etc.), swaps in
the newest items, and only touches lastBuildDate when the episode list changes.
Items that have no <enclosure> get one built from the audio link in the
description, and relative /assets/ links are made absolute.
Standard library only.
"""
import re
import sys
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime

SOURCE_URL = "https://www.clce.org/sermons.rss?id=sermons"
SELF_URL = "https://buddyh68.github.io/sermons-feed/sermons_feed.rss"
BASE_URL = "https://www.clce.org"
FEED_FILE = "sermons_feed.rss"
MAX_ITEMS = 10
UA = "sermons-feed-updater/1.0"

ITEM_RE = re.compile(r"<item>.*?</item>", re.S)
PUBDATE_RE = re.compile(r"<pubDate>(.*?)</pubDate>", re.S)
# Matches src="/assets/audio_files/123" whether the quotes are plain or &quot;
AUDIO_RE = re.compile(r'((?:https?://[^\s"&<]+)?/assets/audio_files/\d+)')

def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def probe(url: str):
    """Return (content_length, content_type) from a HEAD request, with safe defaults."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as resp:
            length = resp.headers.get("Content-Length") or "0"
            ctype = (resp.headers.get("Content-Type") or "audio/mpeg").split(";")[0].strip()
            return length, ctype
    except Exception as exc:
        print(f"HEAD failed for {url}: {exc}")
        return "0", "audio/mpeg"


def add_enclosure(item: str) -> str:
    if "<enclosure" in item:
        return item
    m = AUDIO_RE.search(item)
    if not m:
        return item
    url = m.group(1)
    if url.startswith("/"):
        url = BASE_URL + url
    length, ctype = probe(url)
    if not ctype.startswith("audio"):
        ctype = "audio/mpeg"
    enclosure = f'<enclosure url="{url}" length="{length}" type="{ctype}"/>'
    return item.replace("</item>", f"    {enclosure}\n    </item>")


def absolutize(item: str) -> str:
    return item.replace("&quot;/assets/", f"&quot;{BASE_URL}/assets/")


def item_date(item: str) -> datetime:
    m = PUBDATE_RE.search(item)
    try:
        return parsedate_to_datetime(m.group(1).strip())
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def main() -> None:
    source = fetch(SOURCE_URL)
    items = ITEM_RE.findall(source)
    if not items:
        sys.exit("No <item> elements found in source feed; leaving feed unchanged.")

    # Newest first, keep the last MAX_ITEMS.
    items.sort(key=item_date, reverse=True)
    items = [absolutize(add_enclosure(i)) for i in items[:MAX_ITEMS]]

    with open(FEED_FILE, encoding="utf-8") as f:
        current = f.read()

    first_item = current.find("<item>")
    if first_item == -1:
        sys.exit(f"Could not find existing <item> in {FEED_FILE}.")
    head = current[:first_item].rstrip() + "\n    "
    old_body = current[first_item:]

    new_body = "\n    ".join(i.strip() for i in items) + "\n\n  </channel>\n</rss>\n"

    # Compare ignoring whitespace so formatting noise doesn't trigger a commit.
    if re.sub(r"\s+", "", old_body) == re.sub(r"\s+", "", new_body):
        print("No changes.")
        return

    now = format_datetime(datetime.now(timezone.utc))
    if "<lastBuildDate>" in head:
        head = re.sub(r"<lastBuildDate>.*?</lastBuildDate>",
                      f"<lastBuildDate>{now}</lastBuildDate>", head, flags=re.S)
    else:
        head = head.replace("<description>",
                            f"<lastBuildDate>{now}</lastBuildDate>\n    <description>", 1)
    head = re.sub(r'(<atom:link href=")[^"]*(")', rf"\g<1>{SELF_URL}\g<2>", head, count=1)

    with open(FEED_FILE, "w", encoding="utf-8") as f:
        f.write(head + new_body)
    print(f"Updated {FEED_FILE} with {len(items)} items.")


if __name__ == "__main__":
    main()
