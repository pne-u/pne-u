"""python tests/test_card.py [--previews] : edge cases for scripts/build_card.py, no network.
--previews also writes the edge-case SVGs to qc/ for rendering."""
import datetime, json, math, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import build_card as b
import qc_card

NOW = datetime.datetime(2026, 10, 16, 12, 0, tzinfo=datetime.timezone.utc)
PREVIEWS = "--previews" in sys.argv


def cal(counts):  # counts: {date: n}
    return [{"weeks": [{"contributionDays": [{"date": k, "contributionCount": v} for k, v in counts.items()]}]}]


TOKENS = {"total": 12_762_359_846, "claude": 12_713_967_634, "codex": 48_392_212, "since": "2026-06-26",
          "models": {"Opus": 4_898_166_284, "Sonnet": 3_914_006_491, "Fable": 3_709_325_114, "Haiku": 192_469_745, "Other": 48_392_212}}


def data(counts, langs, tmp, automation=None):
    t = pathlib.Path(tmp)
    (t / "contributions.json").write_text(json.dumps(cal(counts)))
    (t / "languages.json").write_text(json.dumps(langs))
    (t / "tokens.json").write_text(json.dumps(TOKENS))   # token data lives on the `card` branch: tests bring their own
    auto = t / "automation.json"
    auto.write_text(json.dumps(automation)) if automation is not None else auto.unlink(missing_ok=True)
    return b.gather(str(t), NOW, data_dir=str(t))


def day(i):
    return str(NOW.date() - datetime.timedelta(days=i))


def verify(name, d, tmp, max_height=qc_card.MAX_HEIGHT):
    """Build, run the readability/contrast rules on it, optionally keep it for rendering."""
    svg = b.build(d)
    p = pathlib.Path(tmp) / f"{name}.svg"
    p.write_text(svg, encoding="utf-8")
    _, _, _, fails = qc_card.check(p, max_height)
    assert not fails, (name, fails)
    if PREVIEWS:
        (ROOT / "qc").mkdir(exist_ok=True)
        (ROOT / "qc" / f"edge-{name}.svg").write_text(svg, encoding="utf-8")
    return svg


with tempfile.TemporaryDirectory() as tmp:
    # streak maths
    assert b.streaks({day(2): 1, day(1): 1, day(0): 1}, NOW.date()) == (3, 3)
    assert b.streaks({day(3): 1, day(2): 1, day(1): 1, day(0): 0}, NOW.date()) == (3, 3)  # today still 0: count from yesterday
    assert b.streaks({day(5): 1, day(4): 1, day(3): 1, day(1): 0, day(0): 0}, NOW.date()) == (0, 3)
    # moving average: full window, and partial windows when the calendar starts late
    days = {day(i): i % 5 for i in range(40)}
    dates = [NOW.date() - datetime.timedelta(days=i) for i in range(30, -1, -1)]
    assert abs(b.ma7(days, dates)[-1] - sum(days[day(k)] for k in range(7)) / 7) < 1e-9
    assert b.ma7({day(0): 7}, dates)[-1] == 7.0 and b.ma7({}, dates)[0] == 0.0
    # percentages always add up to 100
    assert sum(b.shares({"A": 1, "B": 1, "C": 1}).values()) == 100 and b.shares({}) == {}
    assert sum(b.shares({"Opus": 279, "Sonnet": 201, "Fable": 194, "Other": 180}).values()) == 100
    # US Eastern label and day boundary: 01:58 UTC on Oct 17 is still Oct 16 in New York
    assert b.et_label(datetime.datetime(2026, 10, 17, 1, 58, tzinfo=datetime.timezone.utc)) == "Oct 16, 9:58 PM ET"
    assert b.et_label(datetime.datetime(2026, 1, 15, 17, 5, tzinfo=datetime.timezone.utc)) == "Jan 15, 12:05 PM ET"
    late = datetime.datetime(2026, 10, 17, 1, 58, tzinfo=datetime.timezone.utc)
    t = pathlib.Path(tmp)
    (t / "contributions.json").write_text(json.dumps(cal({"2026-10-16": 4, "2026-10-15": 2})))
    (t / "languages.json").write_text("{}")
    (t / "tokens.json").write_text(json.dumps(TOKENS))
    (t / "automation.json").unlink(missing_ok=True)
    g = b.gather(str(t), late, data_dir=str(t))
    assert g["dates"][-1] == datetime.date(2026, 10, 16) and g["last31"][-1] == 4 and g["cur"] == 2
    # zero states: 0 streak, no languages, zero-activity days, no per-model data
    d = data({day(i): 0 for i in range(40)}, {}, tmp)
    d["tokens"] = {"total": 0, "claude": 0, "codex": 0, "since": "2026-06-26", "models": {}}
    svg = verify("zero", d, tmp)
    assert d["cur"] == 0 and d["best"] == 0 and "No language data" in svg and "of 100B" in svg
    # long token number, long name, hostile text, many stack items, a lone active day
    d = data({day(0): 5}, {"Python": 10, "A very long language name": 5}, tmp)
    d["tokens"] = {"total": 12_345_678_901, "claude": 12_345_678_901, "codex": 0, "since": "2026-06-26",
                   "models": {"Opus": 6_000_000_000, "Sonnet": 5_000_000_000, "Fable": 1_000_000_000, "Other": 345_678_901}}
    d["prof"] = dict(d["prof"], name="Pneu & <Co> Extraordinarily Long Display Name", tagline='say "hi" & <go>')
    d["tools"] = d["tools"] * 4
    svg = verify("long", d, tmp, max_height=None)  # 48 stack icons make this one legitimately tall
    assert "12,345,678,901" in svg and "12.3%" in svg
    # automation filter: the card's own commits never count. A day with only automated commits breaks the streak,
    # a day with real work on top keeps it; activity bars and the total drop the same commits
    auto = {day(2): 3, day(1): 2, day(0): 4}
    d = data({day(3): 5, day(2): 3, day(1): 3, day(0): 6}, {"Python": 1}, tmp, auto)
    assert (d["cur"], d["best"]) == (2, 2) and d["last31"][-4:] == [5, 0, 1, 2] and d["total"] == 8 and d["automated"] == 9
    d = data({day(1): 1, day(0): 2}, {"Python": 1}, tmp, {day(1): 3})                  # more automated than counted: floor at 0
    assert d["last31"][-2:] == [0, 2] and d["cur"] == 1
    assert b.real_days({"a": 4, "b": 0}, {"a": 1, "c": 9}) == {"a": 3, "b": 0}
    assert b.AUTOMATED.match("Update profile card") and b.AUTOMATED.match("Update token totals (12,762,359,846)")
    assert not b.AUTOMATED.match("Update README") and not b.AUTOMATED.match("Card v2: Update profile card layout")
    # the repo's own history: every counted automated commit carries the profile noreply address
    hist = b.automation_by_day()
    assert all(isinstance(v, int) and v > 0 for v in hist.values())
    # current streak colour: ember only while the streak is active
    d = data({day(1): 2, day(0): 3}, {"Python": 1}, tmp)
    assert d["cur"] == 2
    live = b.build(d)
    d = data({day(0): 0}, {"Python": 1}, tmp)
    assert d["cur"] == 0 and b.build(d).count(b.EMBER) < live.count(b.EMBER)


# ---- model rows, goal and language bars: fill length is exactly pct/100 of the track
import re
import xml.etree.ElementTree as ET
import scan_tokens as sc
NS = "{http://www.w3.org/2000/svg}"


def extent(el):
    """(start, end) x of a bar element: rect attributes, or the path's extreme points plus the cap radius."""
    if el.tag == NS + "rect":
        return float(el.get("x")), float(el.get("x")) + float(el.get("width"))
    d = el.get("d")
    xs = [float(m.group(1)) for m in re.finditer(r"(-?\d+\.?\d*) -?\d+\.?\d*", re.sub(r"A\d+\.?\d* \d+\.?\d* 0 0 1", "", d))]
    r = float(re.search(r"A(\d+\.?\d*)", d).group(1))
    return min(xs) - r, max(xs) + r


def ys(el):
    if el.tag == NS + "rect":
        return [float(el.get("y")), float(el.get("y")) + float(el.get("height"))]
    d = re.sub(r"A\d+\.?\d* \d+\.?\d* 0 0 1", "", el.get("d"))
    return [float(m.group(1)) for m in re.finditer(r"-?\d+\.?\d* (-?\d+\.?\d*)", d)]


def fills(root):
    return [e for e in root.iter() if e.get("class") == "fil"]


CASES = {
    "one family at 100%": {"Opus": 5_000},
    "two families": {"Opus": 700, "Sonnet": 300},
    "four families": {"Opus": 400, "Sonnet": 300, "Fable": 200, "Haiku": 100},
    "six families": {"Opus": 300, "Sonnet": 250, "Fable": 200, "Haiku": 150, "Codex": 60, "Gemini": 40},
    "small families fold into Other": {"Opus": 900, "Sonnet": 60, "Fable": 20, "Haiku": 20},
    "Other under 2% is not drawn": {"Opus": 600, "Sonnet": 395, "Other": 5},
}
with tempfile.TemporaryDirectory() as tmp:
    for name, models in CASES.items():
        d = data({day(0): 1}, {"Python": 1}, tmp)
        d["tokens"] = {"total": sum(models.values()), "claude": 0, "codex": 0, "since": "2026-06-26", "models": models}
        svg = b.build(d)
        root = ET.fromstring(svg)
        segs = b.model_segments(models)
        pct = b.shares(dict(segs), 1000)
        assert sum(pct.values()) == 1000, name                                     # shares sum to 100.0%
        rows = [e for e in fills(root) if e.get("data-label") in [k for k, _ in segs]]
        assert [e.get("data-label") for e in rows] == [k for k, _ in segs], (name, "row order/names")
        named = [k for k, _ in segs if k != "Other"]
        assert named == sorted(named, key=lambda k: -dict(segs)[k]) and len(named) <= 4, name
        assert all(v / sum(models.values()) >= 0.03 for k, v in segs if k != "Other"), name
        for e, (k, v) in zip(rows, segs):
            t0, t1 = float(e.get("data-t0")), float(e.get("data-t1"))
            a, z = extent(e)
            assert abs(a - t0) < 0.01 and abs((z - a) - (t1 - t0) * pct[k] / 1000) < 0.01, (name, k, z - a)   # fill == pct of the track
        assert f"{pct[segs[0][0]] / 10:.1f}%" in svg, name
        p = pathlib.Path(tmp) / "x.svg"
        p.write_text(svg, encoding="utf-8")
        assert not qc_card.check(p, None)[3], name
    # goal bar and language bars use the same exact rule
    d = data({day(0): 1}, {"Python": 30, "Go": 12, "C": 1}, tmp)
    root = ET.fromstring(b.build(d))
    for e in fills(root):
        t0, t1, pc = float(e.get("data-t0")), float(e.get("data-t1")), float(e.get("data-pct"))
        a, z = extent(e)
        assert abs(a - t0) < 0.01 and abs((z - a) - (t1 - t0) * min(pc, 100) / 100) < 0.01, (e.get("data-label"), z - a)
    assert {e.get("data-label") for e in fills(root)} >= {"goal", "Python", "Go", "C"}

    # ---- scanner: usage shape in ET, same dedupe input
    now = datetime.datetime(2026, 10, 17, 2, 0, tzinfo=datetime.timezone.utc)        # Oct 16, 10pm ET
    sh = sc.usage_shape([("2026-10-17T01:30:00Z", 100), ("2026-10-16T14:00:00Z", 50), ("2026-09-10T12:00:00Z", 7), ("bad", 1)], now)
    assert sh["today"] == "2026-10-16" and len(sh["days"]) == 14 and sh["days"][-1] == {"date": "2026-10-16", "tokens": 150}
    assert sh["hours"][21] == 1 and sh["hours"][10] == 1 and sum(sh["hours"]) == 2   # 9:30pm and 10am ET; Sep 10 is outside 30 days
    assert sh["weekdays"][4] == 2 and sum(sh["weekdays"]) == 2                         # both Fridays in ET

    # ---- panels: heights, average line, dim/hollow, peaks, letters, against the JSON
    def shape(daily, hours, wk, today="2026-10-16"):
        t = datetime.date.fromisoformat(today)
        return {"today": today, "days": [{"date": str(t - datetime.timedelta(days=13 - i)), "tokens": v} for i, v in enumerate(daily)],
                "hours": hours, "weekdays": wk}

    SAMPLES = {
        "zero days": shape([0, 0, 500, 900, 0, 120, 1000, 0, 0, 400, 800, 0, 300, 1000], [0] * 8 + [3, 9, 4, 0, 0, 0, 0, 0, 0, 0, 0, 12, 2, 1, 0, 0], [5, 9, 4, 8, 7, 0, 3]),
        "ties": shape([100, 100, 40, 100, 40, 100, 100, 100, 100, 100, 100, 100, 100, 100], [5] * 24, [7, 7, 7, 7, 7, 7, 7]),
        "single-day spike": shape([0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 90_000, 0, 0], [0] * 20 + [8, 0, 0, 0], [0, 0, 0, 0, 40, 0, 0]),
        "all zero": shape([0] * 14, [0] * 24, [0] * 7),
    }
    for name, sh in SAMPLES.items():
        d = data({day(0): 1}, {"Python": 1}, tmp)
        d["shape"] = sh
        svg = b.build(d)
        root = ET.fromstring(svg)
        vals = [x["tokens"] for x in sh["days"]]
        mx, avg = max(vals), sum(vals) / 14
        bars = [e for e in root.iter() if e.get("class") == "dbar"]
        nz = [(i, v) for i, v in enumerate(vals) if v]
        stubs = [e for e in root.iter() if e.get("class") == "stub"]
        wk = sh["weekdays"]
        assert len(bars) == len(nz), name
        assert len(stubs) == (14 - len(nz)) + sum(1 for v in wk if v == 0 or max(wk) == 0), name   # hollow stubs: zero days and zero weekdays
        base = float(bars[0].get("data-base")) if bars else None
        peak = vals.index(mx) if mx else None                                        # ties: the first of the maxima
        for e, (i, v) in zip(bars, nz):
            top = float(e.get("data-top"))
            assert top >= mx and top / 1e0 % 1 == 0 and any(abs(top % st) < 1e-6 for st in b.Y_STEPS), name   # chart top: the max rounded up to a nice tick
            h = max(1.5, b.HM * v / top)
            y = ys(e)
            assert abs(min(y) - (base - h)) < 0.01 and abs(max(y) - base) < 0.01 and abs(float(e.get("data-h")) - h) < 0.01, (name, i)
            want = b.EMBER if i == peak else (b.DIM if v < 0.5 * avg else b.INK)
            assert e.get("fill") == want, (name, i, e.get("fill"), want)
        line = [e for e in root.iter() if e.get("class") == "avg"][0]
        assert abs(float(line.get("data-avg")) - avg) < 0.001
        texts = list(root.iter(NS + "text"))
        if mx:
            assert abs(float(line.get("y1")) - (base - b.HM * avg / top)) < 0.01, name
            assert sum(1 for e in bars if e.get("fill") == b.EMBER) == 1, name
            assert f"avg {b.short(avg)}" in [t.text for t in texts], name             # the average line carries its value
            letters = [t.text for t in texts if abs(float(t.get("y")) - (base + b.LET_DY)) < 0.01 and len(t.text or "") == 1]
            assert "".join(letters) == "".join("MTWTFSS"[datetime.date.fromisoformat(x["date"]).weekday()] for x in sh["days"]), (name, letters)
        else:
            pass
        # time of day: peak cell red, label from data
        hrs = sh["hours"]
        reds = []
        if max(hrs):
            hp = hrs.index(max(hrs))
            cells = {int(e.get("data-h")): e.get("fill") for e in root.iter() if e.get("class") == "cell"}
            assert cells[hp] == b.INK and b.EMBER not in cells.values(), name         # peak hour is the brightest cell, no red
            assert f"peak {hp % 12 or 12}{'a' if hp < 12 else 'p'}" in [t.text for t in texts], name
        else:
            assert not reds and not [t.text for t in texts if (t.text or "").startswith("peak ")], name
        # weekday bars: heights, best brightest, weakest dimmer
        for e in [e for e in root.iter() if e.get("class") == "wbar"]:
            v, h = int(e.get("data-v")), float(e.get("data-h"))
            assert abs(h - max(1.5, b.WH * v / max(wk))) < 0.01 and abs((max(ys(e)) - min(ys(e))) - h) < 0.01, name
            if v == min(wk) and max(wk) != min(wk):
                assert e.get("fill") == b.DIM, name
        best = [e for e in root.iter() if e.get("class") == "wbar" and e.get("fill") == b.INK]
        assert (not max(wk) and not best) or (len(best) == 1 and int(best[0].get("data-v")) == max(wk)), name
        p = pathlib.Path(tmp) / "s.svg"
        p.write_text(svg, encoding="utf-8")
        assert not qc_card.check(p, None)[3], name
        if PREVIEWS:
            (ROOT / "qc" / f"shape-{name.replace(' ', '-')}.svg").write_text(svg, encoding="utf-8")

    # ---- handwritten notes: "on a run" only for streaks of 3 or more; wobble is deterministic
    d = data({day(2): 1, day(1): 1, day(0): 1}, {"Python": 1}, tmp)
    assert d["cur"] == 3 and "on a run" in b.build(d)
    d = data({day(1): 1, day(0): 0}, {"Python": 1}, tmp)
    assert d["cur"] == 1 and "on a run" not in b.build(d)
    d1, d2 = data({day(0): 5}, {"Python": 1}, tmp), data({day(0): 5}, {"Python": 1}, tmp)
    assert b.build(d1) == b.build(d2)                                                  # byte-identical rebuilds
    assert b.wob(1, 2, 3) == b.wob(1, 2, 3) and abs(b.wob(7)) <= 1

# ---- polish: value labels, removed text, spacing groups, panel titles
with tempfile.TemporaryDirectory() as tmp:
    assert [b.short(v) for v in (0, 5, 950, 1_200, 48_000_000, 1_234_000_000, 6_278_959, 9_960_000, 999_700_000, 12_300_000_000)] ==         ["0", "5", "950", "1.2K", "48M", "1.2B", "6.3M", "10M", "1.0B", "12B"]
    vals = [0, 6_278_959, 208_125_014, 0, 0, 6_596_181, 0, 0, 129_668_677, 192_071_521, 235_822_793, 6_373_315, 0, 75_839_768]
    d = data({day(0): 1}, {"Python": 1}, tmp)
    d["shape"] = shape(vals, [1] * 24, [1] * 7)
    root = ET.fromstring(b.build(d))
    texts = [t.text for t in root.iter(NS + "text")]
    for gone in ("hollow = no usage", "best day", "peak", "avg"):
        assert gone not in texts, gone                                                   # standalone labels are gone
    assert any((t or "").startswith("avg ") for t in texts) and "breathe" not in texts and "PNEU" not in texts   # the name is drawn as outlines
    labels = {int(t.get("data-day")): (t.text, t.get("fill"), float(t.get("x")), float(t.get("y"))) for t in root.iter(NS + "text") if t.get("data-day")}
    mx = max(vals)
    assert labels[10][0] == "236M" and labels[10][1] == b.EMBER and labels[13][0] == "76M"      # peak (red) and today always labelled
    assert all(vals[i] and labels[i][0] == b.short(vals[i]) for i in labels) and not any(vals[i] == 0 for i in labels)
    boxes = [(x - b.label_w(t) / 2, x + b.label_w(t) / 2, y - 16, y + 5) for t, _, x, y in labels.values()]
    for i, A in enumerate(boxes):
        for B in boxes[i + 1:]:
            assert A[1] + 3 <= B[0] or B[1] + 3 <= A[0] or A[3] + 1 <= B[2] or B[3] + 1 <= A[2], "labels overlap"
    # crowded: neighbours collide, small bars (<15% of the max) lose their label, peak and today keep theirs
    xs = [100 + 20 * i for i in range(6)]
    got = b.daily_labels([1000, 900, 5, 800, 3, 4], xs, {i: 100 for i in range(6)}, 0, 5)
    assert set(got) == {0, 3, 5}, set(got)        # <15% bars (2, 4) skipped, then 900 dropped next to the peak; peak and today kept
    # groups for the spacing QC exist
    ids = {e.get("id") for e in root.iter(NS + "g") if e.get("id")}
    assert "sec-banner" not in ids and {"sec-tokens", "sec-daily", "sec-tod", "sec-weekday", "sec-activity", "sec-streak", "sec-langs", "sec-stack", "sec-footer"} <= ids
    # activity average: dashed line at the mean of the 31 shown values, labelled "avg N"
    d = data({day(0): 6, day(1): 2, day(2): 0, day(3): 16}, {"Python": 1}, tmp)
    root = ET.fromstring(b.build(d))
    line = [e for e in root.iter() if e.get("class") == "avg2"][0]
    mean = sum(d["last31"]) / 31
    assert abs(float(line.get("data-avg")) - mean) < 1e-3 and f"avg {b.fmt_mean(mean)}" in [t.text for t in root.iter(NS + "text")]
    assert b.fmt_mean(7.456) == "7.5" and b.fmt_mean(14.4) == "14"
    # activity peak on the last day sits under "total": its label moves to the bar's left and clears the total figure
    d = data({day(i): (7 if i == 0 else 1) for i in range(31)}, {"Python": 1}, tmp)
    root = ET.fromstring(b.build(d))
    lab = next(t for t in root.iter(NS + "text") if t.get("class") == "apeak")
    tot = next(t for t in root.iter(NS + "text") if (t.find(NS + "tspan") is not None and (t.find(NS + "tspan").text or "").startswith("total")))
    assert lab.get("text-anchor") == "end" and float(lab.get("y")) > float(tot.get("y")) + 4
    # every progress bar fill is the card's red; tracks stay dark grey
    root = ET.fromstring(b.build(d))
    assert all(e.get("fill") == b.EMBER for e in fills(root)) and all(e.get("fill") == b.TRACK for e in root.iter() if e.get("class") == "trk")
    # panel titles: bold, full ink, one per panel
    titles = [t_ for t_ in root.iter(NS + "text") if t_.get("class") == "ptitle"]
    panels = [e for e in root.iter(NS + "rect") if e.get("class") == "panel"]
    assert [t_.text for t_ in titles][:2] == ["Tokens", "Models"] and len(titles) == len(panels) >= 6
    assert all(t_.get("font-weight") == "700" and t_.get("fill") == b.INK for t_ in titles)

# ---- backdrop: moth embedded, ember on the head at the card centre, body in the gutter, art behind every panel
with tempfile.TemporaryDirectory() as tmp:
    svg = b.build(data({day(0): 1}, {"Python": 1}, tmp))
    root = ET.fromstring(svg)
    geo = b.read("moth-backdrop.json")
    img = next(root.iter(NS + "image"))
    assert img.get("href").startswith("data:image/webp;base64,") and "<script" not in svg
    glow = next(e for e in root.iter(NS + "circle") if e.get("class") == "glow")
    assert abs(float(glow.get("cx")) - b.W / 2) < 0.01 and float(glow.get("cy")) < b.TOP                       # lit end centred in the title band
    assert abs(float(img.get("x")) + geo["head"][0] - b.W / 2) < 0.01                                            # moth centred on the gutter
    cw = (b.W - 2 * b.MG - b.GUT) / 2
    panels = [e for e in root.iter(NS + "rect") if e.get("class") == "panel"]
    assert all(float(e.get("x")) + float(e.get("width")) <= b.MG + cw + 0.01 or float(e.get("x")) >= b.MG + cw + b.GUT - 0.01 for e in panels)
    assert all(float(e.get("y")) >= b.TOP - 0.01 for e in panels)                                                 # nothing on the title band
    order = [svg.index(k) for k in ('id="sec-backdrop"', 'class="panel"')]
    assert order == sorted(order)                                                                                # art first, data on top
    bottoms = {round(float(e.get("y")) + float(e.get("height")), 2) for e in panels}
    left_bottom = max(float(e.get("y")) + float(e.get("height")) for e in panels if float(e.get("x")) < b.W / 2)
    right_bottom = max(float(e.get("y")) + float(e.get("height")) for e in panels if float(e.get("x")) > b.W / 2)
    assert abs(left_bottom - right_bottom) < 0.01                                                                # columns end together
    # streak strip: 14 days, filled exactly where the (automation-free) count is above zero
    with tempfile.TemporaryDirectory() as tmp2:
        dd = data({day(i): (0 if i in (2, 5) else 1) for i in range(20)}, {"Python": 1}, tmp2, {day(5): 0, day(3): 1})
        cells = [e for e in ET.fromstring(b.build(dd)).iter(NS + "rect") if e.get("class") == "sday"]
        assert len(cells) == 14 and [int(e.get("data-v")) > 0 for e in cells] == [v > 0 for v in dd["last31"][-14:]]
        assert [e.get("fill") != "none" for e in cells][-6:] == [False, True, False, False, True, True] and dd["cur"] == 2
    wm = root.find(".//" + NS + "g[@id='wordmark']")
    assert wm is not None and wm.get("aria-label") == "PNEU" and len(list(wm)) == 4
    texts = [t_.text for t_ in root.iter(NS + "text")]
    assert "systems for human performance" in texts and "builds websites" in texts and any((t_ or "").startswith("Updated ") for t_ in texts)
print("all edge-case checks passed")
