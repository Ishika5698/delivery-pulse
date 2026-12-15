"""Turn the full export from Apps Script into the two small files the page downloads.
   days.json   - last 60 sessions: VWAP, DEL QTY, DEL % (shown first)
   prices.json - last 60 sessions: High, Low, Close (loaded right after)
   Numbers are exact: VWAP and prices are stored in paise as the change from the previous day.
   Usage: python3 build_data.py raw.json"""
import datetime, json, sys

KEEP_DAYS, SERIES = 60, ("EQ", "BE", "SM", "ST")   # the page offers 30 and 60 days and these series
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


def build(d, now):
    assert d.get("dates") and d.get("rows"), "no data returned"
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
    return ({"updated": now, "watch": {"status": (d.get("watch") or {}).get("status", "")},
             "dates": d["dates"][-KEEP_DAYS:], "files": len(d.get("uploads") or d["dates"]), "hidden": hidden, "rows": days},
            {"updated": now, "rows": prices})


if __name__ == "__main__":
    raw = json.load(open(sys.argv[1]))
    now = raw.get("updated") or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name, part in zip(("days.json", "prices.json"), build(raw, now)):
        json.dump(part, open(name, "w"), separators=(",", ":"))
