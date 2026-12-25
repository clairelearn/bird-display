"""
Dawn chorus report, woodblock style.

Fetches this morning's birds from a BirdWeather station and draws the
report as index.html (800x480) for the e-paper display.

  python3 build_dawn.py                 today's real data
  python3 build_dawn.py --date 2026-09-30
  python3 build_dawn.py --demo          made-up busy May morning, for testing layout

Needs:  python3 -m pip install pillow   (measures text with the fonts in fonts/ so labels fit)
"""
import json
import math
import pathlib
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, date, time, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

# ---------------- Settings ----------------
STATION_ID = "29832"            # BirdNET-Pi - Kniveton, Derbyshire
PLACE = "Kniveton"
LAT, LON = 53.05, -1.69
MORNING_ENDS = time(8, 0)
MIN_CONFIDENCE = 0.7
RARE_CONFIDENCE = 0.95          # birds seldom heard here need to be this sure, to weed out mishearings
RARE_BELOW = 10                 # "seldom" = fewer than this many detections in the last 30 days
MAX_CHORUS = 8                  # birds on the arc after first light
MAX_NIGHT = 4                   # birds in the night sky
OUTPUT = "index.html"
UK = ZoneInfo("Europe/London")

# Inks (swap for pure #000000 etc. if those print crisper on the panel)
INK, PAPER, RED, YELLOW, BLUE, GREEN = "#1b1b1b", "#f2efe6", "#b5302a", "#e6b92e", "#24508f", "#3e6e3a"

DROP_PREFIXES = ("Eurasian ", "Common ", "European ", "Northern ")
SHORT_NAMES = {"Ring-necked Pheasant": "Pheasant"}   # too long for the lists


def short_name(name):
    if name in SHORT_NAMES:
        return SHORT_NAMES[name]
    for p in DROP_PREFIXES:
        if name.startswith(p):
            return name[len(p):]
    return name


# ---------------- Sun ----------------
def sun_time(day, zenith):
    rad, deg = math.radians, math.degrees
    n = day.timetuple().tm_yday
    lng_hour = LON / 15
    t = n + ((6 - lng_hour) / 24)
    m = 0.9856 * t - 3.289
    l = (m + 1.916 * math.sin(rad(m)) + 0.020 * math.sin(rad(2 * m)) + 282.634) % 360
    ra = deg(math.atan(0.91764 * math.tan(rad(l)))) % 360
    ra += (math.floor(l / 90) * 90) - (math.floor(ra / 90) * 90)
    ra /= 15
    sin_dec = 0.39782 * math.sin(rad(l))
    cos_dec = math.cos(math.asin(sin_dec))
    cos_h = (math.cos(rad(zenith)) - sin_dec * math.sin(rad(LAT))) / (cos_dec * math.cos(rad(LAT)))
    h = (360 - deg(math.acos(cos_h))) / 15
    ut = (h + ra - 0.06571 * t - 6.622 - lng_hour) % 24
    return (datetime.combine(day, time(0), tzinfo=timezone.utc) + timedelta(hours=ut)).astimezone(UK)


# ---------------- BirdWeather ----------------
def ask(query):
    req = urllib.request.Request("https://app.birdweather.com/graphql",
                                 data=json.dumps({"query": query}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        result = json.load(resp)
    if "errors" in result:
        raise SystemExit("BirdWeather said no:\n" + json.dumps(result["errors"], indent=2))
    return result["data"]


def detections_between(start, end):
    found, cursor = [], None
    while True:
        after = f', after: "{cursor}"' if cursor else ""
        page = ask("""{ station(id: "%s") { detections(first: 100, confidenceGte: %s%s) {
            nodes { timestamp confidence species { commonName } }
            pageInfo { hasNextPage endCursor } } } }""" % (STATION_ID, MIN_CONFIDENCE, after))["station"]["detections"]
        for d in page["nodes"]:
            when = datetime.fromisoformat(d["timestamp"]).astimezone(UK)
            if when < start:
                return sorted(found)
            if when < end:
                found.append((when, d["species"]["commonName"], d["confidence"]))
        if not page["pageInfo"]["hasNextPage"]:
            return sorted(found)
        cursor = page["pageInfo"]["endCursor"]


def month_counts():
    data = ask("""{ station(id: "%s") { topSpecies(limit: 100, period: {count: 30, unit: "day"}) {
        count species { commonName } } } }""" % STATION_ID)
    return {e["species"]["commonName"]: e["count"] for e in data["station"]["topSpecies"]}


def trusted(name, confidence, month):
    """Common birds pass at MIN_CONFIDENCE; rarely heard ones need RARE_CONFIDENCE."""
    return month.get(name, 0) >= RARE_BELOW or confidence >= RARE_CONFIDENCE


def real_data(day):
    midnight = datetime.combine(day, time(0), tzinfo=UK)
    end = datetime.combine(day, MORNING_ENDS, tzinfo=UK)
    month = month_counts()
    dets = [(t, s) for t, s, conf in detections_between(midnight, end) if trusted(s, conf, month)]
    today = Counter(s for _, s in dets)
    new = {s for s in today if month.get(s, 0) <= today[s]}
    return {"day": day, "detections": dets, "new": new}


def demo_data():
    day = date(2026, 5, 12)
    def at(hm): return datetime.combine(day, time(*hm), tzinfo=UK)
    plan = [
        ("Tawny Owl", (1, 10), 6), ("Mallard", (0, 40), 3), ("Common Moorhen", (2, 30), 2),
        ("Eurasian Curlew", (3, 40), 1), ("Canada Goose", (3, 55), 1),
        ("European Robin", (4, 45), 40), ("Eurasian Blackbird", (4, 47), 55), ("Song Thrush", (4, 55), 22),
        ("Eurasian Wren", (5, 2), 30), ("Great Tit", (5, 5), 18), ("Eurasian Blue Tit", (5, 7), 12),
        ("Common Chiffchaff", (5, 30), 15), ("Eurasian Blackcap", (5, 41), 9),
        ("Common Wood-Pigeon", (5, 44), 25), ("Eurasian Collared-Dove", (6, 10), 7),
    ]
    dets = []
    for name, hm, n in plan:
        t0 = at(hm)
        for i in range(n):
            dets.append((t0 + timedelta(minutes=i * 3), name))
    dets = [d for d in dets if d[0] < at((8, 0))]
    return {"day": day, "detections": sorted(dets), "new": {"Common Chiffchaff", "Eurasian Blackcap"}}


# ---------------- Work out the report ----------------
def summarise(data):
    day = data["day"]
    first_light, sunrise = sun_time(day, 96), sun_time(day, 90.833)
    dets = data["detections"]
    night = [(t, s) for t, s in dets if t < first_light]
    chorus = [(t, s) for t, s in dets if t >= first_light]

    night_by = defaultdict(list)
    for t, s in night:
        night_by[s].append(t)
    night_list = sorted(night_by.items(), key=lambda kv: -len(kv[1]))[:MAX_NIGHT]
    night_list = sorted([(ts[0], s, len(ts)) for s, ts in night_list])

    firsts = {}
    for t, s in chorus:
        firsts.setdefault(s, t)
    first_songs = sorted((t, s) for s, t in firsts.items())

    return {
        "day": day, "first_light": first_light, "sunrise": sunrise,
        "night": night_list,
        "chorus": first_songs[:MAX_CHORUS], "chorus_extra": max(0, len(first_songs) - MAX_CHORUS),
        "early": first_songs[0] if first_songs else None,
        "top": Counter(s for _, s in chorus).most_common(3),
        "new": sorted(s for s in data["new"] if s in {x for _, x in dets}),
        "species": len({s for _, s in dets}), "calls": len(dets),
    }


# ---------------- Draw ----------------
CX, CY, R = 360, 330, 250
RS = R + 90


def pt(a, rr):
    return CX + rr * math.cos(math.radians(a)), CY - rr * math.sin(math.radians(a))


def arc(a1, a2, rr):
    x1, y1 = pt(a1, rr); x2, y2 = pt(a2, rr)
    return f"M{x1:.1f} {y1:.1f} A{rr} {rr} 0 0 1 {x2:.1f} {y2:.1f}"


def sector(a1, a2, rr):
    x1, y1 = pt(a1, rr); x2, y2 = pt(a2, rr)
    return f"M{CX} {CY} L{x1:.1f} {y1:.1f} A{rr} {rr} 0 0 1 {x2:.1f} {y2:.1f} Z"


def bird_shape(x, y, col):
    return (f'<path d="M{x-16:.1f} {y-6:.1f} Q{x-6:.1f} {y-12:.1f} {x:.1f} {y:.1f} Q{x+6:.1f} {y-12:.1f} {x+16:.1f} {y-6:.1f} '
            f'Q{x+6:.1f} {y-6:.1f} {x:.1f} {y+3:.1f} Q{x-6:.1f} {y-6:.1f} {x-16:.1f} {y-6:.1f} Z" fill="{col}"/>')


FONT_DIR = pathlib.Path(__file__).resolve().parent / "fonts"
FONT_FILES = {"sans": "WorkSans-Variable.ttf", "serif": "ShipporiMincho-ExtraBold-latin.ttf",
              "mono": "SpaceMono-Regular.ttf", "mono-bold": "SpaceMono-Bold.ttf"}
_fonts = {}


def text_width(s, size=15, weight=400, family="sans", spacing=0):
    """Width in px of text as the browser draws it, measured with the same fonts
    (in fonts/). Falls back to a cautious guess if Pillow or a font is missing."""
    key = (family, size, weight)
    if key not in _fonts:
        try:
            from PIL import ImageFont
            f = ImageFont.truetype(str(FONT_DIR / FONT_FILES[family]), size)
            if family == "sans":
                f.set_variation_by_axes([weight])
            _fonts[key] = f
        except Exception:
            _fonts[key] = None
    f = _fonts[key]
    w = f.getlength(s) if f else len(s) * size * 0.62
    return w + spacing * len(s)


def fit_text(s, max_w, size, weight=400, family="sans"):
    """Shorten s with an ellipsis until it fits max_w."""
    if text_width(s, size, weight, family) <= max_w:
        return s
    while len(s) > 1 and text_width(s + "…", size, weight, family) > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def overlaps(b, boxes):
    return any(not (b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3]) for o in boxes)


SKY_BOTTOM = CY - 18                        # keep sky labels clear of the waves


def in_night_sky(b):
    for x, y in ((b[0], b[1]), (b[2], b[1]), (b[0], b[3]), (b[2], b[3])):
        dx, dy = x - CX, CY - y
        if y > SKY_BOTTOM or math.hypot(dx, dy) > RS - 6:
            return False
        if math.degrees(math.atan2(dy, dx)) < 101:
            return False
    return True


# Fixed areas, in SVG coordinates (the page is 800x480 with a 3px border, so subtract 3).
TITLE_BOX = (560, 14, 780, 156)             # "Dawn chorus" box, measured in the browser, plus a margin
WAVES_TOP = 318
LIST_X, LIST_TOP, LIST_STEP = 616, 176, 19  # numbered running order under the title box
LIST_RIGHT = 789
NIGHT_STRIP = (32, SKY_BOTTOM - 20, 262, SKY_BOTTOM + 2)   # "also in the night" line, low in the sky
STATS_WIDTH = 754                           # inner width of the bottom stats row


def in_page(b):
    return b[0] >= 10 and b[2] <= 784 and b[1] >= 10 and b[3] <= WAVES_TOP - 2


def stats_row(rep):
    """The boxes along the bottom. Tries the full wording at the largest size that fits
    one line, then trims (fewer birds, shorter lists) and shrinks until it does."""
    serif = "font-family: 'Shippori Mincho', Georgia, serif; font-weight: 800;"
    small = "font-size: 11px; letter-spacing: 0.14em;"

    def items(level):
        out = []
        if rep["early"]:
            t, s = rep["early"]
            out.append(("EARLY BIRD", f"{short_name(s)} {t:%H:%M}", INK))
        else:
            out.append(("EARLY BIRD", "Still quiet", INK))
        if rep["top"]:
            k = (3, 2, 1)[level]
            out.append(("MOST BIRDS", " · ".join(f"{short_name(s)} {n}" for s, n in rep["top"][:k]), INK))
        if rep["new"]:
            names = [short_name(s) for s in rep["new"]]
            k = (2, 1, 0)[level]
            if k:
                text = ", ".join(names[:k]) + (f" +{len(names) - k}" if len(names) > k else "")
            else:
                text = f"{len(names)} bird{'s' if len(names) != 1 else ''}"
            out.append(("NEW THIS MONTH", text, GREEN))
        return out

    def width(its, size):
        gaps = 12 * (len(its) - 1)
        return gaps + sum(max(text_width(v, size, family="serif"), text_width(l, 11, spacing=1.54)) + 30
                          for l, v, _ in its)

    tries = [(0, 18), (0, 16), (1, 18), (1, 16), (0, 14), (1, 14), (2, 16), (2, 14)]
    level, size, wrap = 2, 14, True
    for lv, sz in tries:
        if width(items(lv), sz) <= STATS_WIDTH:
            level, size, wrap = lv, sz, False
            break
    box = f"background: {PAPER}; border: 2px solid {INK}; padding: 6px 12px; display: flex; flex-direction: column; flex: 0 1 auto; min-width: 0;"
    value = "white-space: normal;" if wrap else "white-space: nowrap; overflow: hidden; text-overflow: ellipsis;"
    return [f'<div style="{box}"><span style="{small} white-space: nowrap;">{label}</span>'
            f'<span style="{serif} font-size: {size}px; line-height: 1.25; color: {col}; {value}">{escape(text)}</span></div>'
            for label, text, col in items(level)]


def render(rep):
    fl, sr = rep["first_light"], rep["sunrise"]
    fl_min = fl.hour * 60 + fl.minute
    end_min = MORNING_ENDS.hour * 60

    def angle(t):
        m = t.hour * 60 + t.minute + t.second / 60
        if m <= fl_min:
            return 180 - (m / fl_min) * 80
        return 100 - ((m - fl_min) / (end_min - fl_min)) * 100

    svg, labels = [], []
    placed = [TITLE_BOX,
              (0, WAVES_TOP, 800, 480),            # waves and stats
              (CX - 96, CY - 96, CX + 96, CY)]     # sun

    # night sky with dotted stripes
    svg.append(f'<path d="{sector(180, 100, RS)}" fill="{BLUE}"/>')
    for rr in range(40, RS, 22):
        svg.append(f'<path d="{arc(180, 100, rr)}" fill="none" stroke="{PAPER}" stroke-width="1" stroke-dasharray="2 8"/>')
    svg.append(f'<circle cx="{CX}" cy="{CY}" r="92" fill="{RED}"/>')
    svg.append(f'<path d="{arc(180, 0, R)}" fill="none" stroke="{INK}" stroke-width="2" stroke-dasharray="1 7" stroke-linecap="round"/>')

    new = set(rep["new"])

    def label_box(text, name, tx, ty, anchor, note, size=15):
        w = text_width(name, size, 700) + text_width(text[len(name):], size) + 2
        if note:
            w = max(w, text_width(note, 12))
        h = 34 if note else 19
        x0 = tx if anchor == "start" else tx - w
        return (x0 - 4, ty - 15, x0 + w + 4, ty - 15 + h)

    # ---- night birds: label beside the bird if there's a clean spot in the sky,
    #      otherwise name it on one line low in the sky ----
    def place_night(boxes):
        out, missed = [], []
        for t, s, n in rep["night"]:
            a = angle(t); bx, by = pt(a, R)
            name = short_name(s) + (f" ×{n}" if n > 1 else "")
            note = "new this month" if s in new else ""
            cands = []
            for dist in (0, 24):
                for dy in (20, -12):
                    for side in (1, -1):
                        cands.append((bx + side * 14, by + dy + (dist if dy > 0 else -dist), "start" if side > 0 else "end", dist > 0))
            done = False
            for text in (f"{name} {t:%H:%M}", name):
                for tx, ty, anchor, lead in cands:
                    box = label_box(text, name, tx, ty, anchor, note)
                    if in_night_sky(box) and not overlaps(box, boxes):
                        boxes.append(box)
                        out.append((bx, by, tx, ty, anchor, lead, text, name, note, box))
                        done = True
                        break
                if done:
                    break
            if not done:
                missed.append(name)
        return out, missed

    night_out, night_missed = place_night(list(placed))
    if night_missed:
        # try again with the low strip kept free for the names that don't fit
        night_out, night_missed = place_night(list(placed) + [NIGHT_STRIP])
        placed.append(NIGHT_STRIP)
    for bx, by, tx, ty, anchor, lead, text, name, note, box in night_out:
        placed.append(box)
        if lead:
            labels.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{tx:.1f}" y2="{ty-5:.1f}" stroke="{PAPER}" stroke-width="1"/>')
        labels.append(f'<rect x="{box[0]:.1f}" y="{box[1]:.1f}" width="{box[2]-box[0]:.1f}" height="{box[3]-box[1]:.1f}" rx="3" fill="{BLUE}"/>')
        labels.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="15" text-anchor="{anchor}" fill="{PAPER}"><tspan font-weight="700">{escape(name)}</tspan>{escape(text[len(name):])}</text>')
        if note:
            labels.append(f'<text x="{tx:.1f}" y="{ty+16:.1f}" font-size="12" font-style="italic" text-anchor="{anchor}" fill="{YELLOW}">{note}</text>')
    if night_missed:
        sx0, sy0, sx1, sy1 = NIGHT_STRIP
        room = sx1 - sx0 - 8
        lead = "also "
        shown = []
        for i, nm in enumerate(night_missed):
            rest = len(night_missed) - i - 1
            trial = " · ".join(shown + [nm]) + (f" +{rest}" if rest else "")
            if text_width(lead, 13) + text_width(trial, 13, 700) > room:
                break
            shown.append(nm)
        more = len(night_missed) - len(shown)
        body = " · ".join(shown) + (f" +{more}" if more else "")
        if not shown:
            body = f"{len(night_missed)} more birds"
        w = text_width(lead, 13) + text_width(body, 13, 700)
        labels.append(f'<rect x="{sx0:.1f}" y="{sy1 - 20:.1f}" width="{w + 8:.1f}" height="19" rx="3" fill="{BLUE}"/>')
        labels.append(f'<text x="{sx0 + 4}" y="{sy1 - 6}" font-size="13" fill="{PAPER}"><tspan font-style="italic">{lead}</tspan><tspan font-weight="700">{escape(body)}</tspan></text>')
    if not rep["night"]:
        qx, qy = pt(140, R * 0.62)
        labels.append(f'<text x="{qx:.1f}" y="{qy:.1f}" font-size="17" font-style="italic" text-anchor="middle" fill="{PAPER}">a quiet night</text>')
    for t, s, n in rep["night"]:
        bx, by = pt(angle(t), R)
        svg.append(bird_shape(bx, by, PAPER))

    # first light and sunrise: small markers on the arc, labelled beside them
    def marker(a, label, filled):
        x, y = pt(a, R)
        fill = RED if filled else PAPER
        labels.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{fill}" stroke="{INK}" stroke-width="2"/>')
        w = text_width(label, 13)
        ix, iy = pt(a, R - 26)
        for lx, ly, anchor in ((x + 12, y + 20, "start"), (ix, iy, "middle"), (x + 12, y - 12, "start"),
                               (x - 12, y + 20, "end"), (x - 12, y - 12, "end"), (ix, iy + 18, "middle")):
            x0 = lx if anchor == "start" else lx - w / 2 if anchor == "middle" else lx - w
            box = (x0 - 4, ly - 12, x0 + w + 4, ly + 6)
            list_zone = (LIST_X - 4, LIST_TOP - 18, LIST_RIGHT, WAVES_TOP)   # may be needed for the numbered list
            if not overlaps(box, placed + [list_zone]) and in_page(box) and not in_night_sky(box):
                placed.append(box)
                labels.append(f'<text x="{lx:.1f}" y="{ly+2:.1f}" font-size="13" font-style="italic" text-anchor="{anchor}" fill="{INK}">{label}</text>')
                return

    marker(100, f"first light {fl:%-H:%M}", False)
    sa = angle(sr)
    if sa >= 0:
        marker(sa, f"sunrise {sr:%-H:%M}", True)

    # ---- chorus birds: labels beside the birds if they all fit cleanly, otherwise a numbered list ----
    chorus_pts = []
    for t, sp in rep["chorus"]:
        a = angle(t); bx, by = pt(a, R)
        chorus_pts.append((t, sp, a, bx, by))

    def try_floating():
        trial = list(placed)
        out = []
        for t, sp, a, bx, by in chorus_pts:
            note = "new this month" if sp in new else ""
            if a > 60:
                x, y = pt(a, R + 12); tx, ty, anchor = x - 20, y - 6, "end"
            else:
                (tx, ty), anchor = pt(a, R + 30), "start"
            name = short_name(sp)
            box = label_box(f"{name} {t:%H:%M}", name, tx, ty, anchor, note)
            if not in_page(box) or overlaps(box, trial):
                return None
            trial.append(box)
            out.append((tx, ty, anchor, sp, t, note, box))
        return out

    floating = try_floating()
    for t, sp, a, bx, by in chorus_pts:
        svg.append(bird_shape(bx, by, INK))

    extra = rep["chorus_extra"]
    if floating is not None:
        for tx, ty, anchor, sp, t, note, box in floating:
            placed.append(box)
            labels.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="15" text-anchor="{anchor}" fill="{INK}"><tspan font-weight="700">{escape(short_name(sp))}</tspan> {t:%H:%M}</text>')
            if note:
                labels.append(f'<text x="{tx:.1f}" y="{ty+16:.1f}" font-size="12" font-style="italic" text-anchor="{anchor}" fill="{GREEN}">{note}</text>')
        if extra:
            mx, my = CX + R + 16, CY - 26
            box = (mx - 4, my - 15, mx + text_width(f"+{extra} more", 15, 700) + 4, my + 4)
            if overlaps(box, placed) or not in_page(box):
                mx, my = 640, 300
            labels.append(f'<text x="{mx}" y="{my}" font-size="15" font-weight="700" fill="{INK}">+{extra} more</text>')
    elif chorus_pts:
        # the running order list under the title box; as many rows as fit above the waves
        rows = int((WAVES_TOP - 8 - LIST_TOP) / LIST_STEP) + 1
        shown = chorus_pts
        if len(chorus_pts) + (1 if extra else 0) > rows:
            shown = chorus_pts[:rows - 1]
            extra += len(chorus_pts) - len(shown)
        elif extra:
            shown = chorus_pts
        ly = LIST_TOP - LIST_STEP
        list_start = len(labels)
        for i, (t, sp, a, bx, by) in enumerate(shown, start=1):
            ly += LIST_STEP
            col = GREEN if sp in new else INK
            room = LIST_RIGHT - (LIST_X + 24) - text_width(f"{t:%H:%M} ", 12)
            size = 14
            name = short_name(sp)
            while size > 11 and text_width(name, size, 700) > room:
                size -= 1
            name = fit_text(name, room, size, 700)
            labels.append(f'<circle cx="{LIST_X + 9}" cy="{ly-5}" r="9" fill="{INK}"/>')
            labels.append(f'<text x="{LIST_X + 9}" y="{ly-1}" font-size="11" font-weight="700" text-anchor="middle" fill="{PAPER}">{i}</text>')
            labels.append(f'<text x="{LIST_X + 24}" y="{ly}" font-size="{size}" fill="{col}"><tspan font-size="12" style="font-variant-numeric: tabular-nums">{t:%H:%M}</tspan> <tspan font-weight="700">{escape(name)}</tspan></text>')
        if extra:
            ly += LIST_STEP
            labels.append(f'<text x="{LIST_X + 24}" y="{ly}" font-size="13" font-style="italic" fill="{INK}">+{extra} more after</text>')
        list_box = (LIST_X - 4, LIST_TOP - 18, LIST_RIGHT, ly + 6)
        placed.append(list_box)
        # a paper panel behind the list so late birds or the arc never show through it
        labels.insert(list_start, f'<rect x="{list_box[0]}" y="{list_box[1]}" width="{list_box[2]-list_box[0]}" height="{list_box[3]-list_box[1]}" fill="{PAPER}"/>')

        # numbered badges near each bird: straight out from it if there's room, otherwise the nearest
        # free spot, joined to its bird by a short line that doesn't cross other birds, badges or lines
        def crosses(p1, p2, q1, q2):
            def side(a, b, c):
                return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            return (side(p1, p2, q1) * side(p1, p2, q2) < 0) and (side(q1, q2, p1) * side(q1, q2, p2) < 0)

        def line_hits_box(p1, p2, box):
            for k in range(1, 20):
                x = p1[0] + (p2[0] - p1[0]) * k / 20
                y = p1[1] + (p2[1] - p1[1]) * k / 20
                if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                    return True
            return False

        bird_boxes = [(bx - 17, by - 13, bx + 17, by + 5) for t, sp, a, bx, by in chorus_pts]
        markers = [pt(100, R)] + ([pt(angle(sr), R)] if angle(sr) >= 0 else [])
        marker_boxes = [(mx - 10, my - 10, mx + 10, my + 10) for mx, my in markers]
        badges, leads = [], []
        for i, (t, sp, a, bx, by) in enumerate(shown, start=1):
            others = [b for j, b in enumerate(bird_boxes) if j != i - 1] + marker_boxes
            home = (bx, by - 4)
            best = None
            for rr in (R + 22, R + 40, R + 58, R - 26, R - 44, R + 76):
                for da in (0, -6, 6, -12, 12, -18, 18, -24, 24):
                    x, y = pt(a + da, rr)
                    b = (x - 11, y - 11, x + 11, y + 11)
                    if not in_page(b) or overlaps(b, placed + others):
                        continue
                    if any(math.hypot(x - ox, y - oy) < 23 for ox, oy in badges):
                        continue
                    straight = rr == R + 22 and da == 0
                    bad = 0
                    if not straight:
                        # brushing past a bunched-up neighbour is fine; crossing labels, badges or lines is not
                        bad += 0.2 * sum(line_hits_box(home, (x, y), ob) for ob in others)
                        bad += sum(line_hits_box(home, (x, y), ob) for ob in placed[3:] + [
                            (ox - 10, oy - 10, ox + 10, oy + 10) for ox, oy in badges])
                        bad += sum(crosses(home, (x, y), l1, l2) for l1, l2 in leads)
                    cost = bad * 10 + math.hypot(x - bx, y - by) / 10 + abs(da) / 12
                    if best is None or cost < best[0]:
                        best = (cost, x, y, straight)
            if best is None:   # last resort: straight out, clear of other badges
                rr = R + 22
                x, y = pt(a, rr)
                while any(math.hypot(x - ox, y - oy) < 23 for ox, oy in badges) and rr < R + 200:
                    rr += 10
                    x, y = pt(a, rr)
                best = (0, x, y, rr == R + 22)
            _, x, y, straight = best
            badges.append((x, y))
            placed.append((x - 11, y - 11, x + 11, y + 11))
            if not straight:
                d = math.hypot(x - home[0], y - home[1]) or 1
                ux, uy = (x - home[0]) / d, (y - home[1]) / d
                x1, y1 = home[0] + ux * 7, home[1] + uy * 7
                x2, y2 = x - ux * 10, y - uy * 10
                leads.append(((home[0], home[1]), (x, y)))
                labels.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{INK}" stroke-width="1"/>')
            labels.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{INK}"/>')
            labels.append(f'<text x="{x:.1f}" y="{y+4.5:.1f}" font-size="12" font-weight="700" text-anchor="middle" fill="{PAPER}">{i}</text>')

    if not rep["chorus"]:
        quiet = f"no song before {MORNING_ENDS:%-H}am"
        w = text_width(quiet, 16)
        for a, rr in ((45, R + 34), (30, R + 30), (20, R + 30), (60, R - 50), (40, R - 60)):
            qx, qy = pt(a, rr)
            box = (qx - 4, qy - 14, qx + w + 4, qy + 6)
            if in_page(box) and not overlaps(box, placed):
                placed.append(box)
                labels.append(f'<text x="{qx:.1f}" y="{qy:.1f}" font-size="16" font-style="italic" fill="{INK}">{quiet}</text>')
                break

    # waves
    waves = []
    for i, (yy, col) in enumerate([(CY - 6, BLUE), (CY + 26, INK), (CY + 58, BLUE), (CY + 90, INK), (CY + 122, BLUE)]):
        x = -((i % 2) * 30)
        d = f"M{x} {yy+30} "
        while x < 820:
            d += f"Q{x+15} {yy-6} {x+30} {yy+8} Q{x+38} {yy+16} {x+46} {yy+6} Q{x+52} {yy+22} {x+60} {yy+30} "
            x += 60
        waves.append(f'<path d="{d}L820 480 L0 480 Z" fill="{col}" stroke="{PAPER}" stroke-width="2.5" stroke-linejoin="round"/>')

    stats = stats_row(rep)
    serif = "font-family: 'Shippori Mincho', Georgia, serif; font-weight: 800;"

    day = rep["day"]
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=800, height=480">
<title>Dawn chorus</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Shippori+Mincho:wght@500;800&family=Work+Sans:wght@400;600;700&family=Space+Mono:wght@400;700&display=swap">
<style>
  html, body {{ margin: 0; padding: 0; width: 800px; height: 480px; overflow: hidden; background: {PAPER}; }}
  body {{ font-family: "Work Sans", "Helvetica Neue", sans-serif; color: {INK}; }}
  svg text {{ font-family: "Work Sans", "Helvetica Neue", sans-serif; }}
</style>
</head>
<body>
<div style="width: 800px; height: 480px; box-sizing: border-box; border: 3px solid {INK}; position: relative; overflow: hidden;">
  <svg width="794" height="474" viewBox="0 0 794 474" role="img" aria-label="Dawn chorus report">
    {"".join(svg)}
    {"".join(waves)}
    {"".join(labels)}
  </svg>
  <div style="position: absolute; top: 20px; right: 22px; width: 176px; background: {PAPER}; border: 3px solid {RED}; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px;">
    <span style="{serif} font-size: 30px; line-height: 1;">Dawn chorus</span>
    <span style="font-size: 12px; letter-spacing: 0.12em;">{escape(PLACE.upper())} · {day.day} {day:%b}</span>
    <span style="font-size: 12px; border-top: 1px solid {INK}; padding-top: 4px; margin-top: 2px;">First light {fl:%-H:%M} · Sunrise {sr:%-H:%M}</span>
  </div>
  <div style="position: absolute; left: 20px; right: 20px; bottom: 16px; display: flex; gap: 12px;">
    {"".join(stats)}
  </div>
</div>
</body>
</html>
'''


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--demo" in args:
        data = demo_data()
    else:
        day = date.fromisoformat(args[args.index("--date") + 1]) if "--date" in args else date.today()
        data = real_data(day)
    rep = summarise(data)
    with open(OUTPUT, "w") as f:
        f.write(render(rep))
    print(f"Wrote {OUTPUT} for {rep['day']:%a %d %b}: {rep['species']} species, {rep['calls']} calls, "
          f"{len(rep['night'])} in the night sky, {len(rep['chorus'])} on the arc"
          + (f" (+{rep['chorus_extra']} more)" if rep["chorus_extra"] else ""))