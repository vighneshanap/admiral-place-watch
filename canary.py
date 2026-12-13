#!/usr/bin/env python3
"""Temporary canary (until 15 Dec 2026): proves the 10-minute pipeline is alive by pushing
the newest Hacker News post to a SEPARATE ntfy topic, at most once an hour."""
import json, os, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
TOPIC = os.environ["CANARY_TOPIC"]
now = datetime.now(ZoneInfo("Europe/London"))
if now.minute >= 10 and not os.environ.get("CANARY_FORCE"):  # only the first run of each hour pushes
    print("canary: not this run"); raise SystemExit
req = urllib.request.Request("https://hacker-news.firebaseio.com/v0/newstories.json", headers={"User-Agent": "Mozilla/5.0"})
top = json.load(urllib.request.urlopen(req, timeout=30))[0]
item = json.load(urllib.request.urlopen(f"https://hacker-news.firebaseio.com/v0/item/{top}.json", timeout=30))
status = open("last_status.txt").read() if os.path.exists("last_status.txt") else "real check status unknown"
night = now.hour >= 23 or now.hour < 7
body = (f"Pipeline alive at {now:%H:%M}. Real Taylor Wimpey check: {status}.\n"
        f"Newest HN post: {item.get('title', '?')}")
headers = {"Title": f"Canary {now:%a %H:%M} - watch is running", "Priority": "low" if night else "default",
           "Tags": "white_check_mark", "Click": f"https://news.ycombinator.com/item?id={top}"}
import time
for i in range(4):
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{TOPIC}", data=body.encode(), headers=headers, method="POST"), timeout=30).read(); break
    except Exception as e:
        print("retry", e); time.sleep(15 * (i + 1))
print("canary pushed", top)
