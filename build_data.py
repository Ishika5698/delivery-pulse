"""Turn the full export from Apps Script into the small files the page downloads.
   latest.json              - which version is newest, its dates and status (tiny, always checked first)
   data/<version>-dNN.json  - last 60 sessions: VWAP, DEL QTY, DEL % (shown first)
   data/<version>-pNN.json  - the same stocks: High, Low, Close (filled in right after)
   GitHub Pages sends each uncached file slowly, so the rows are split into PARTS files that download side by side.
   The version is in the file name, so parts of two refreshes can never be mixed. The previous version is kept for pages still loading it.
   Numbers are exact: VWAP and prices are stored in paise as the change from the previous day.
   Usage: python3 build_data.py raw.json"""
import datetime, glob, json, os, re, sys

PARTS, KEEP_DAYS, SERIES = 20, 60, ("EQ", "BE", "SM", "ST")   # the page offers 30 and 60 days and these series
HIGH, LOW, CLOSE, VWAP, TRD, DEL, DPER = 1, 2, 3, 4, 5, 6, 7


def delta(values):
    out, prev = [], 0
    for v in values:
        if v is None:
            out.append(None)
        else:
            k = round(v * 100)
            assert abs(k / 100 - v) < 1e-9, f"more than 2 decimals: {v}"
            out.append(k - prev)
            prev = k
    return out


def drop_empty_dates(d):
    """Weekends and holidays can appear with data for only a stock or two (8 Nov 2026 had one): leave those dates out."""
    n = [sum(1 for r in d["rows"] if r["cells"][i]) for i in range(len(d["dates"]))]
    keep = [i for i, x in enumerate(n) if x >= max(n) * 0.2]
    print(f"{len(keep)} sessions kept, {len(n) - len(keep)} nearly empty dates skipped, latest skipped:", [d["dates"][i] for i in range(len(n)) if i not in keep][-3:])
    return {**d, "dates": [d["dates"][i] for i in keep],
            "rows": [{**r, "cells": [r["cells"][i] for i in keep]} for r in d["rows"]]}


def build(d, now):
    assert d.get("dates") and d.get("rows"), "no data returned"
    d = drop_empty_dates(d)
    days, prices = [], []
    for r in d["rows"]:
        if r["series"] not in SERIES:
            continue
        cells = r["cells"][-KEEP_DAYS:]
        if not any(cells):
            continue
        get = lambda i: [c[i] if c else None for c in cells]
        dels, dper = get(DEL), get(DPER)
        if r["series"] in ("BE", "ST"):   # trade-for-trade: every trade is delivery
            for j, c in enumerate(cells):
                if c and dels[j] is None and c[TRD] is not None:
                    dels[j] = c[TRD]
                    if dper[j] is None:
                        dper[j] = 100
        has = 1 if all(cells) else [1 if c else 0 for c in cells]
        days.append([r["symbol"], r["series"], has, delta(get(VWAP)), dels, dper])
        prices.append([delta(get(HIGH)), delta(get(LOW)), delta(get(CLOSE))])
    hidden = sum(r["series"] not in SERIES for r in d["rows"])
    version = re.sub(r"\D", "", now)[:14]
    latest = {"v": version, "parts": PARTS, "updated": now, "watch": {"status": (d.get("watch") or {}).get("status", "")},
              "dates": d["dates"][-KEEP_DAYS:], "files": len(d.get("uploads") or d["dates"]), "hidden": hidden}
    return latest, days, prices


def save(name, part):
    with open(name, "w") as f:
        json.dump(part, f, separators=(",", ":"))


if __name__ == "__main__":
    raw = json.load(open(sys.argv[1]))
    now = raw.get("updated") or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    latest, days, prices = build(raw, now)
    os.makedirs("data", exist_ok=True)
    size = -(-len(days) // PARTS)
    for n in range(PARTS):
        save(f"data/{latest['v']}-d{n:02}.json", days[n * size:(n + 1) * size])
        save(f"data/{latest['v']}-p{n:02}.json", prices[n * size:(n + 1) * size])
    save("latest.json", latest)
    versions = sorted({os.path.basename(f).split("-")[0] for f in glob.glob("data/*-*.json")})
    for old in versions[:-2]:
        for f in glob.glob(f"data/{old}-*.json"):
            os.remove(f)
