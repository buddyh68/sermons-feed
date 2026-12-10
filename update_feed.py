#!/usr/bin/env python3
"""Rebuild sermons_feed.rss with the newest MAX_ITEMS episodes from the source feed.

Keeps your existing channel header (title, artwork, categories, etc.), swaps in
the newest items, and only touches lastBuildDate when the episode list changes.
Standard library only.
"""
import re
import sys
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime

SOURCE_URL = "https://www.clce.org/sermons.rss?id=sermons"
SELF_URL = "https://buddyh68.github.io/sermons-feed/sermons_feed.rss"
FEED_FILE = "sermons_feed.rss"
MAX_ITEMS = 10

ITEM_RE = re.compile(r"<item>.*?</item>", re.S)
PUBDATE_RE = re.compile(r"<pubDate>(.*?)</pubDate>", re.S)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "sermons-feed-updater/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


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
    items = items[:MAX_ITEMS]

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
    head = re.sub(r"<lastBuildDate>.*?</lastBuildDate>",
                  f"<lastBuildDate>{now}</lastBuildDate>", head, flags=re.S)
    head = re.sub(r'(<atom:link href=")[^"]*(")', rf"\g<1>{SELF_URL}\g<2>", head, count=1)

    with open(FEED_FILE, "w", encoding="utf-8") as f:
        f.write(head + new_body)
    print(f"Updated {FEED_FILE} with {len(items)} items.")


if __name__ == "__main__":
    main()
