#!/usr/bin/env python3
"""Every-10-minute checker for new Trusdale / Lydford / Easedale plots at Admiral Place, Shorncliffe Heights.
Sends a loud (urgent) ntfy push. Usage: python watch.py [--test]"""
import html, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BASE = "https://www.taylorwimpey.co.uk/new-homes/folkestone/shorncliffe-heights"
WANTED = ("trusdale", "lydford", "easedale")
PHONE = "01303 883723"
TOPIC = os.environ.get("NTFY_TOPIC", "")
LON = ZoneInfo("Europe/London")
OPEN_H, CLOSE_H = 10, 17

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "ignore"), r.geturl().rstrip("/"), r.status

def push(title, body, url, priority="urgent", at=None):
    headers = {"Title": title.encode("utf-8").decode("latin-1", "ignore"), "Priority": priority,
               "Tags": "rotating_light,house", "Click": url,
               "Actions": f"view, Call sales office, tel:{PHONE.replace(' ', '')}; view, Open plot, {url}"}
    if at: headers["At"] = str(int(at))
    req = urllib.request.Request(f"https://ntfy.sh/{TOPIC}", data=body.encode(), headers=headers, method="POST")
    for i in range(5):  # retry: ntfy can rate-limit shared GitHub runner IPs
        try:
            urllib.request.urlopen(req, timeout=30).read(); return
        except Exception as e:
            print("push retry", i, e); time.sleep(20 * (i + 1))
    raise RuntimeError("ntfy push failed")

def alert(items, test=False):
    """items: list of (house, plot, url, price). Sends ONE combined push (+ morning reminders if office closed)."""
    now = datetime.now(LON)
    lines = [f"- {h} plot {p} {pr}".rstrip() for h, p, u, pr in items]
    if len(items) == 1:
        h, p, u, pr = items[0]; title = f"CALL NOW: {h} plot {p} released"
    else:
        title = f"CALL NOW: {len(items)} plots released at Admiral Place"
    url = items[0][2] if len(items) == 1 else BASE
    body = "\n".join(lines) + f"\nCall {PHONE} (sales office 10:00-17:00)."
    push(title, body, url)
    if not test and not (OPEN_H <= now.hour < CLOSE_H):
        nxt = now.replace(hour=OPEN_H, minute=0, second=0, microsecond=0)
        if now.hour >= OPEN_H: nxt += timedelta(days=1)
        for mins, lbl in ((-30, "Office opens in 30 min"), (0, "Office OPEN now - CALL")):
            push(f"{lbl}: " + title.split(": ", 1)[1], body, url, at=(nxt + timedelta(minutes=mins)).timestamp())

UNAVAILABLE = ("under offer", "reserved", "sold")

def trusdale_statuses(page):
    """{plot: status} for every Trusdale listed in Admiral Place (house type says Admiral Place, or 6xx plot)."""
    out = {}
    for m in re.finditer(r'"PlotNumber":"(\d+)","HouseType":"([^"]+)".{0,400}?"MarketingMessage":"([^"]*)"', html.unescape(page)):
        p, h, msg = m.groups()
        if "trusdale" in h.lower() and ("admiral place" in h.lower() or 600 <= int(p) <= 699):
            out.setdefault(p, msg)
    return out

def is_available(msg): return not any(w in msg.lower() for w in UNAVAILABLE)

def main():
    if not TOPIC: sys.exit("NTFY_TOPIC not set")
    if "--test" in sys.argv:
        alert([("TEST Trusdale", "000", f"{BASE}/plot-601", "(test)")], test=True); print("test push sent"); return
    alerted = set(open("alerted.txt").read().split()) if os.path.exists("alerted.txt") else set()
    base = set(json.load(open("baseline.json")))
    page, _, code = get(BASE)
    pairs = dict(re.findall(r'"plotNumber":"(\d+)","houseType":"([^"]+)"', page))
    if len(pairs) < 3: sys.exit(f"listing page looks wrong ({code}, {len(pairs)} plots)")
    found = {p: h for p, h in pairs.items()
             if p not in base and any(w in h.lower() for w in WANTED) and 600 <= int(p) <= 699}
    for p in ("607", "649"):
        if p in found or p in base: continue
        try:
            _, eff, c = get(f"{BASE}/plot-{p}")
            if c == 200 and eff.endswith(f"plot-{p}"): found[p] = "The Trusdale"
        except Exception as e: print("probe", p, e)
    # Trusdale anywhere in Admiral Place coming back on sale (e.g. 601 offer falls through)
    prev = json.load(open("statuses.json")) if os.path.exists("statuses.json") else {}
    now_st = trusdale_statuses(page)
    back = [p for p, msg in now_st.items() if p in prev and not is_available(prev[p]) and is_available(msg)]
    if now_st and now_st != prev:
        json.dump(now_st, open("statuses.json", "w"), indent=1, sort_keys=True)
    new, items = [], []
    for p in sorted(back):
        url = f"{BASE}/plot-{p}"
        items.append(("The Trusdale (back on sale)", p, url, "")); print("BACK ON SALE", p, prev[p], "->", now_st[p])
    for p, h in sorted(found.items()):
        if p in alerted: continue
        url = f"{BASE}/plot-{p}"
        try:
            m = re.search(r'"price":\s*"(\d+)"', get(url)[0]); price = f"£{int(m.group(1)):,}" if m else ""
        except Exception: price = ""
        items.append((h, p, url, price)); new.append(p); print("ALERT", p, h, price)
    if items: alert(items)
    if new:
        with open("alerted.txt", "a") as f: f.write("\n".join(new) + "\n")
    print("checked", datetime.now(LON).isoformat(timespec="minutes"), sorted(pairs.items()))
    with open("last_status.txt", "w") as f:
        f.write(f"{len(pairs)} plots seen, {len(new)} new alert(s)")

if __name__ == "__main__": main()
