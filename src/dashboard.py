"""Dashboard (Tools > Dashboard, Ctrl+D): pages of widgets (big value, gauge, bar, lamp, sparkline) that show points
of the main window poll and of the Devices window side by side. No polling of its own: it shows what the app already
reads (MasterApp.feed). Pure logic only (no Tk) so it can be tested and reused: layout, colours, value formatting."""
import collections
import json
import math
import re
import time

TYPES = ("value", "gauge", "bar", "lamp", "spark")
TYPE_LABELS = {"value": "Big value", "gauge": "Gauge", "bar": "Bar", "lamp": "Lamp (on / off)",
               "spark": "Sparkline"}
FONT_SIZES = ("S", "M", "L", "XL")
FONT_SCALE = {"S": 0.75, "M": 1.0, "L": 1.3, "XL": 1.7}
COLOR_KEYS = ("bg", "title", "value", "accent", "track", "off", "alarm")
COLOR_LABELS = {"bg": "Background", "title": "Title text", "value": "Value text", "accent": "Accent / lamp on",
                "track": "Gauge / bar track", "off": "Lamp off", "alarm": "Alarm"}
MAX_WIDGETS = 64          # per page
MAX_COLUMNS = 8
MAX_PAGES = 20
ROTATE_CHOICES = (0, 5, 10, 15, 30, 60)   # auto page switch every N seconds (0 = off)
SPARK_KEEP = 300          # samples kept per point for sparklines
STALE_S = 10.0            # no new value for this long -> shown as stale

THEMES = {
    "Dark": {"page": "#14171c", "bg": "#22272f", "title": "#9aa4b2", "value": "#f2f4f7", "accent": "#3ea6ff",
             "track": "#3a414c", "off": "#4a515c", "alarm": "#e5484d"},
    "Light": {"page": "#eef1f5", "bg": "#ffffff", "title": "#59606b", "value": "#111111", "accent": "#1a64d6",
              "track": "#dde2e8", "off": "#c3c8cf", "alarm": "#d93025"},
    "Control room": {"page": "#0b1a12", "bg": "#10261a", "title": "#7fb89a", "value": "#d8ffe6", "accent": "#35d07f",
                     "track": "#1f3d2c", "off": "#28402f", "alarm": "#ff5a4f"},
    "High contrast": {"page": "#000000", "bg": "#000000", "title": "#ffff00", "value": "#ffffff", "accent": "#00ffff",
                      "track": "#404040", "off": "#404040", "alarm": "#ff0000"},
}
DEFAULT_THEME = "Dark"
DASH_DEFAULT = {"pages": [{"name": "Page 1", "columns": 3, "tile_h": 150, "page": THEMES[DEFAULT_THEME]["page"],
                           "widgets": []}], "active": 0, "rotate_s": 0}

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


# ---------- colours ----------
def norm_color(c, default):
    """'#rgb' / '#rrggbb' (any case) -> '#rrggbb' lower case; anything else -> default."""
    if isinstance(c, str):
        c = c.strip()
        if re.fullmatch(r"#[0-9a-fA-F]{3}", c):
            c = "#" + "".join(ch * 2 for ch in c[1:])
        if _HEX.fullmatch(c):
            return c.lower()
    return default


def theme_colors(theme=DEFAULT_THEME):
    t = THEMES.get(theme, THEMES[DEFAULT_THEME])
    return {k: t[k] for k in COLOR_KEYS}


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(color):
    color = norm_color(color, "#000000")
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b):
    """WCAG contrast ratio 1..21 between two colours."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def readable_on(bg):
    """Black or white, whichever reads better on bg."""
    return "#111111" if contrast(bg, "#111111") >= contrast(bg, "#ffffff") else "#ffffff"


def contrast_warnings(colors, wtype):
    """[(key, ratio)] of text colours that are hard to read on the tile background (WCAG < 3:1)."""
    keys = ["title", "value"]
    out = []
    for k in keys:
        r = contrast(colors["bg"], colors[k])
        if r < 3.0:
            out.append((k, r))
    return out


# ---------- widget definitions ----------
def _num_or_blank(v):
    """'' / None -> ''; a number or numeric text -> normalised text; anything else raises ValueError."""
    if v is None:
        return ""
    if isinstance(v, bool):
        raise ValueError("not a number")
    if isinstance(v, (int, float)):
        if not math.isfinite(v):
            raise ValueError("not a finite number")
        return f"{v:g}"
    s = str(v).strip()
    if s == "":
        return ""
    f = float(s.replace(",", "."))
    if not math.isfinite(f):
        raise ValueError("not a finite number")
    return f"{f:g}"


def new_widget(wtype="value", source="", point="", theme=DEFAULT_THEME):
    return {"id": "", "type": wtype, "source": source, "point": point, "title": "", "unit": "", "decimals": "Auto",
            "min": "", "max": "", "on_at": "", "on_text": "ON", "off_text": "OFF", "span": 1, "font": "M",
            "colors": theme_colors(theme)}


def validate_widget(raw, theme=DEFAULT_THEME):
    """Raw dict -> (widget, {field: error}). The widget is None when it cannot be used at all."""
    errs = {}
    if not isinstance(raw, dict):
        return None, {"widget": "not an object"}
    w = new_widget(theme=theme)
    t = raw.get("type", "value")
    if t not in TYPES:
        errs["type"] = f"unknown type {t!r}"
        t = "value"
    w["type"] = t
    for k in ("id", "source", "point", "title", "unit", "on_text", "off_text"):
        v = raw.get(k, w[k])
        w[k] = str(v)[:80] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else w[k]
    if not w["point"].strip():
        errs["point"] = "choose a point"
    dec = raw.get("decimals", "Auto")
    if dec in ("Auto", "", None):
        w["decimals"] = "Auto"
    else:
        try:
            d = int(dec)
            if not 0 <= d <= 6:
                raise ValueError
            w["decimals"] = d
        except (TypeError, ValueError):
            errs["decimals"] = "Auto or 0..6"
    for k in ("min", "max", "on_at"):
        try:
            w[k] = _num_or_blank(raw.get(k, ""))
        except (TypeError, ValueError):
            errs[k] = "a number or empty"
    if not errs.get("min") and not errs.get("max") and w["min"] != "" and w["max"] != "" \
            and float(w["min"]) >= float(w["max"]):
        errs["max"] = "must be greater than Min"
    try:
        span = int(raw.get("span", 1))
        if not 1 <= span <= MAX_COLUMNS:
            raise ValueError
        w["span"] = span
    except (TypeError, ValueError):
        errs["span"] = f"1..{MAX_COLUMNS}"
    f = raw.get("font", "M")
    w["font"] = f if f in FONT_SIZES else "M"
    cols = raw.get("colors") if isinstance(raw.get("colors"), dict) else {}
    for k in COLOR_KEYS:
        if k in cols and norm_color(cols[k], None) is None:
            errs["color." + k] = "use #rrggbb"
        w["colors"][k] = norm_color(cols.get(k), w["colors"][k])
    return w, errs


def new_page(name="Page 1", theme=DEFAULT_THEME):
    return {"name": name, "columns": 3, "tile_h": 150, "page": THEMES.get(theme, THEMES[DEFAULT_THEME])["page"],
            "widgets": []}


def _norm_page(d, where, seen, warn, name):
    """One page -> normalised page; widget ids are made unique across the whole dashboard (seen)."""
    out = new_page(name)
    nm = d.get("name")
    if isinstance(nm, str) and nm.strip():
        out["name"] = nm.strip()[:40]
    try:
        c = int(d.get("columns", out["columns"]))
        out["columns"] = c if 1 <= c <= MAX_COLUMNS else out["columns"]
    except (TypeError, ValueError):
        warn.append(f"{where}.columns: bad value ignored")
    try:
        h = int(d.get("tile_h", out["tile_h"]))
        out["tile_h"] = min(max(h, 80), 400)
    except (TypeError, ValueError):
        warn.append(f"{where}.tile_h: bad value ignored")
    out["page"] = norm_color(d.get("page"), out["page"])
    for i, raw in enumerate((d.get("widgets") or [])[:MAX_WIDGETS] if isinstance(d.get("widgets"), list) else []):
        w, errs = validate_widget(raw)
        if w is None or "point" in errs:
            warn.append(f"{where} widget {i + 1}: " + "; ".join(f"{k} {v}" for k, v in errs.items()) + " - skipped")
            continue
        if errs:
            warn.append(f"{where} widget {i + 1}: " + "; ".join(f"{k} {v}" for k, v in errs.items())
                        + " - default used")
        if not w["id"] or w["id"] in seen:
            w["id"] = next_id(seen)
        seen.add(w["id"])
        out["widgets"].append(w)
    return out


def norm_dashboard(d):
    """Raw JSON -> (dashboard {'pages': [...], 'active', 'rotate_s'} with every key present, [warnings]).
    The single-page form of 1.5.0 ({'columns', 'tile_h', 'page', 'widgets'}) becomes page 1. Bad widgets are dropped,
    bad fields defaulted, page names made unique."""
    warn = []
    out = {"pages": [], "active": 0, "rotate_s": 0}
    if not isinstance(d, dict):
        if d is not None:
            warn.append("dashboard: not an object - empty dashboard used")
        out["pages"].append(new_page())
        return out, warn
    raw_pages = d.get("pages")
    if raw_pages is None:  # 1.5.0: one page at the top level
        raw_pages = [d]
    elif not isinstance(raw_pages, list):
        warn.append("dashboard.pages: not a list - empty dashboard used")
        raw_pages = []
    seen, names = set(), set()
    for i, rp in enumerate(raw_pages[:MAX_PAGES]):
        if not isinstance(rp, dict):
            warn.append(f"dashboard page {i + 1}: not an object - skipped")
            continue
        pg = _norm_page(rp, f"dashboard page {i + 1}", seen, warn, f"Page {i + 1}")
        pg["name"] = unique_name(pg["name"], names)
        names.add(pg["name"].lower())
        out["pages"].append(pg)
    if len(raw_pages) > MAX_PAGES:
        warn.append(f"dashboard: only the first {MAX_PAGES} pages are kept")
    if not out["pages"]:
        out["pages"].append(new_page())
    try:
        a = int(d.get("active", 0))
        out["active"] = a if 0 <= a < len(out["pages"]) else 0
    except (TypeError, ValueError):
        out["active"] = 0
    r = d.get("rotate_s", 0)
    out["rotate_s"] = r if r in ROTATE_CHOICES else 0
    return out, warn


def unique_name(name, taken_lower):
    """name, or 'name (2)', 'name (3)' ... not in taken_lower (lower-case names)."""
    n, k = name, 2
    while n.lower() in taken_lower:
        n = f"{name} ({k})"
        k += 1
    return n


def all_ids(dash):
    return {w["id"] for pg in dash["pages"] for w in pg["widgets"]}


def find_widget(dash, wid):
    """(page index, widget) of a widget id, or (None, None)."""
    for i, pg in enumerate(dash["pages"]):
        for w in pg["widgets"]:
            if w["id"] == wid:
                return i, w
    return None, None


def move_to_page(dash, wid, target):
    """Move a widget to the end of another page. Returns False when it cannot (unknown, same page or page full)."""
    src, w = find_widget(dash, wid)
    if w is None or not 0 <= target < len(dash["pages"]) or target == src \
            or len(dash["pages"][target]["widgets"]) >= MAX_WIDGETS:
        return False
    dash["pages"][src]["widgets"].remove(w)
    dash["pages"][target]["widgets"].append(w)
    return True


def next_id(taken):
    i = 1
    while f"w{i}" in taken:
        i += 1
    return f"w{i}"


def apply_theme(page, theme):
    """Recolour one page (its background and every widget on it) with a theme, in place. Returns the page."""
    t = THEMES.get(theme)
    if t is None:
        raise ValueError(f"unknown theme {theme!r}")
    page["page"] = t["page"]
    for w in page["widgets"]:
        w["colors"] = theme_colors(theme)
    return page


# ---------- auto build ----------
# Preset groups that hold settings or identity rather than live values: left out unless asked for.
SETTING_GROUPS = ("config", "comm", "options", "info", "diagnostic", "setpoint")
# Pages list lamps first (status / alarms), then measured values, then counters, then anything else.
GROUP_RANK = ("alarm", "status", "measure", "output", "input", "demand", "thd", "energy", "counter", "totalizer")
COUNTER_UNITS = ("kwh", "wh", "mwh", "kvarh", "kvah", "ah", "m3", "l")
AUTO_PER_PAGE = 24        # widgets on one auto-built page before it continues on 'Name (2)'


def _rank(group):
    g = (group or "").lower()
    for i, name in enumerate(GROUP_RANK):
        if g == name or g.startswith(name + "_"):
            return i
    return len(GROUP_RANK)


def _two_state(enum):
    """An enum with exactly the states 0 and 1 -> (off text, on text), else None."""
    if enum and set(map(str, enum)) == {"0", "1"}:
        return str(enum.get("0", enum.get(0)))[:80], str(enum.get("1", enum.get(1)))[:80]
    return None


def suggest_widget(pt, source="", theme=DEFAULT_THEME):
    """A widget for one point: {'key', 'label', 'unit', 'type' (bool, uint16, ... or '' for a plain register),
    'min', 'max', 'enum', 'group'}. Rules, in order:
    on/off (bool or an enum of 0 / 1) -> Lamp; unit % -> Bar; Min and Max known -> Gauge; else Big value."""
    w = new_widget("value", source, str(pt["key"]), theme)
    w["title"] = str(pt.get("label") or pt["key"])[:80] if pt.get("label") != pt["key"] else ""
    w["unit"] = str(pt.get("unit") or "")[:80]
    lo, hi = pt.get("min"), pt.get("max")
    rng = all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (lo, hi)) \
        and lo < hi
    two = _two_state(pt.get("enum"))
    if pt.get("type") == "bool" or two:
        w["type"] = "lamp"
        if two:
            w["off_text"], w["on_text"] = two
        w["unit"] = ""
    elif w["unit"].strip().startswith("%"):
        w["type"] = "bar"
        w["min"], w["max"] = (f"{lo:g}", f"{hi:g}") if rng else ("0", "100")
    elif rng and w["unit"].strip().lower() not in COUNTER_UNITS:
        w["type"] = "gauge"
        w["min"], w["max"] = f"{lo:g}", f"{hi:g}"
    return w


def auto_columns(n):
    return 4 if n >= 7 else 3 if n >= 3 else max(1, n)


def auto_pages(sources, theme=DEFAULT_THEME, settings=False, per_page=AUTO_PER_PAGE):
    """sources: [{'source': id ('' = main window), 'name': page name, 'points': [point dicts, see suggest_widget]}]
    -> pages (no widget ids yet). One page per source (continued on 'Name (2)', ... past per_page widgets); lamps
    first, then measurements, then counters; settings groups (SETTING_GROUPS) only when settings is True."""
    pages = []
    per_page = max(1, min(int(per_page), MAX_WIDGETS))
    for s in sources:
        pts = [p for p in s.get("points", []) if settings or (p.get("group") or "").lower() not in SETTING_GROUPS]
        ws = [suggest_widget(p, s.get("source", ""), theme) for p in pts]
        order = {id(w): (0 if w["type"] == "lamp" else 1, _rank(p.get("group")), i)
                 for i, (w, p) in enumerate(zip(ws, pts))}
        ws.sort(key=lambda w: order[id(w)])
        name = str(s.get("name") or "Main window")[:34]
        for k in range(0, len(ws), per_page):
            chunk = ws[k:k + per_page]
            pg = new_page(name if k == 0 else f"{name} ({k // per_page + 1})", theme)
            pg["columns"] = auto_columns(len(chunk))
            pg["widgets"] = chunk
            pages.append(pg)
    return pages


def add_pages(dash, pages, replace=False):
    """Put auto-built pages into a dashboard (in place): after the existing pages, or instead of them (replace).
    A dashboard that is one empty page counts as empty. Gives ids and unique page names; stops at MAX_PAGES.
    -> (pages added, pages left out). The first added page becomes the page shown."""
    if replace or (len(dash["pages"]) == 1 and not dash["pages"][0]["widgets"]):
        dash["pages"] = []
    ids = all_ids(dash)
    names = {p["name"].lower() for p in dash["pages"]}
    first, added = len(dash["pages"]), 0
    for pg in pages:
        if len(dash["pages"]) >= MAX_PAGES:
            break
        pg = json_copy(pg)
        pg["name"] = unique_name(pg["name"], names)
        names.add(pg["name"].lower())
        for w in pg["widgets"]:
            w["id"] = next_id(ids)
            ids.add(w["id"])
        dash["pages"].append(pg)
        added += 1
    if not dash["pages"]:
        dash["pages"].append(new_page())
    dash["active"] = min(first, len(dash["pages"]) - 1)
    return added, len(pages) - added


def merge_pages(dash, pages, mode="add"):
    """Put pages into a dashboard (in place). mode 'add' / 'replace': see add_pages. 'replace_pages': a page whose
    name matches an existing page (case ignored) takes its place; the others are added at the end.
    -> (pages changed or added, pages left out)."""
    if mode != "replace_pages":
        return add_pages(dash, pages, replace=mode == "replace")
    by_name = {p["name"].lower(): i for i, p in enumerate(dash["pages"])}
    new, swapped, first = [], 0, None
    for pg in pages:
        i = by_name.get(pg["name"].lower())
        if i is None:
            new.append(pg)
            continue
        old_ids = {w["id"] for w in dash["pages"][i]["widgets"]}
        ids = all_ids(dash) - old_ids
        pg = json_copy(pg)
        pg["name"] = dash["pages"][i]["name"]
        for w in pg["widgets"]:
            w["id"] = next_id(ids)
            ids.add(w["id"])
        dash["pages"][i] = pg
        swapped += 1
        first = i if first is None else min(first, i)
    added, left = add_pages(dash, new) if new else (0, 0)
    if first is not None:
        dash["active"] = first
    return swapped + added, left


def json_copy(x):
    return json.loads(json.dumps(x))


def count_types(pages):
    """{type: count} over the widgets of some pages."""
    out = {}
    for pg in pages:
        for w in pg["widgets"]:
            out[w["type"]] = out.get(w["type"], 0) + 1
    return out


# ---------- layout ----------
def layout(widgets, columns, width, tile_h, gap=10, pad=10):
    """Flow the widgets left to right into `columns` columns; a widget spans `span` columns (never more than fit).
    -> ([(widget_id, x0, y0, x1, y1)], total_height)."""
    columns = max(1, int(columns))
    cw = max(40.0, (width - 2 * pad - (columns - 1) * gap) / columns)
    out, col, row = [], 0, 0
    for w in widgets:
        span = min(max(1, int(w.get("span", 1))), columns)
        if col + span > columns:
            col, row = 0, row + 1
        x0 = pad + col * (cw + gap)
        y0 = pad + row * (tile_h + gap)
        out.append((w["id"], x0, y0, x0 + span * cw + (span - 1) * gap, y0 + tile_h))
        col += span
        if col >= columns:
            col, row = 0, row + 1
    rows = row + (1 if col else 0)
    return out, pad * 2 + rows * tile_h + max(0, rows - 1) * gap


def hit(rects, x, y):
    for wid, x0, y0, x1, y1 in rects:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return wid
    return None


# ---------- live values ----------
class DashData:
    """Latest value + short history of every point that the app reads (fed from MasterApp.feed, Tk thread)."""

    def __init__(self, keep=SPARK_KEEP, clock=time.time):
        self.keep, self.clock = keep, clock
        self.latest = {}      # (source, key) -> (t, value)
        self.hist = {}        # (source, key) -> deque[(t, float)]
        self.src_ok = {}      # source -> (t, ok)

    def feed(self, source, t, values, ok=True):
        self.src_ok[source] = (t, bool(ok))
        if not ok:
            return
        for k, v in values.items():
            key = (source, str(k))
            self.latest[key] = (t, v)
            f = as_number(v)
            if f is not None:
                h = self.hist.get(key)
                if h is None:
                    h = self.hist[key] = collections.deque(maxlen=self.keep)
                h.append((t, f))

    def forget(self, source):
        for d in (self.latest, self.hist):
            for k in [k for k in d if k[0] == source]:
                del d[k]
        self.src_ok.pop(source, None)

    def clear(self):
        self.latest.clear()
        self.hist.clear()
        self.src_ok.clear()

    def value(self, source, key):
        return self.latest.get((source, str(key)))

    def history(self, source, key):
        return list(self.hist.get((source, str(key)), ()))


def as_number(v):
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)) and math.isfinite(v):
        return float(v)
    return None


def fmt_number(v, decimals="Auto"):
    if decimals != "Auto":
        return f"{v:.{int(decimals)}f}"
    if float(v).is_integer() and abs(v) < 1e15:
        return str(int(v))
    a = abs(v)
    d = 1 if a >= 100 else 2 if a >= 1 else 3
    return f"{v:.{d}f}".rstrip("0").rstrip(".")


def lamp_on(widget, v):
    f = as_number(v)
    if f is None:
        return bool(v)
    if widget.get("on_at", "") != "":
        return f >= float(widget["on_at"])
    return f != 0


def tile_state(widget, data, alarm=False, now=None):
    """Everything a tile needs to be drawn: {'text', 'frac', 'on', 'status', 'alarm', 'hist', 'unit', 'title',
    'lo', 'hi'}; status is 'ok', 'stale', 'error' or 'none' (never read)."""
    now = data.clock() if now is None else now
    src, key = widget["source"], widget["point"]
    st = {"title": widget["title"] or key, "unit": widget["unit"], "alarm": bool(alarm), "text": "--",
          "frac": None, "on": None, "hist": [], "lo": None, "hi": None, "status": "none"}
    got = data.value(src, key)
    sok = data.src_ok.get(src)
    if got is not None:
        t, v = got
        st["status"] = "ok" if now - t <= STALE_S else "stale"
        if sok is not None and not sok[1] and sok[0] >= t:
            st["status"] = "error"
        f = as_number(v)
        wt = widget["type"]
        if wt == "lamp":
            st["on"] = lamp_on(widget, v)
            st["text"] = widget["on_text"] if st["on"] else widget["off_text"]
        elif f is None:
            st["text"] = str(v)
        elif isinstance(v, bool):
            st["text"] = widget["on_text"] if v else widget["off_text"]
        else:
            st["text"] = fmt_number(f, widget["decimals"])
        if f is not None and wt in ("gauge", "bar"):
            lo, hi = gauge_range(widget, data.history(src, key))
            st["lo"], st["hi"] = lo, hi
            st["frac"] = 0.0 if hi == lo else min(1.0, max(0.0, (f - lo) / (hi - lo)))
        if wt == "spark":
            st["hist"] = [p for p in data.history(src, key) if now - p[0] <= 600]
    elif sok is not None and not sok[1]:
        st["status"] = "error"
    return st


def gauge_range(widget, hist):
    """(lo, hi): the widget's Min / Max; a blank side comes from the values seen (0..100 with no values)."""
    vals = [v for _t, v in hist]
    lo = float(widget["min"]) if widget["min"] != "" else (min(min(vals), 0.0) if vals else 0.0)
    hi = float(widget["max"]) if widget["max"] != "" else (max(vals) * 1.2 if vals and max(vals) > 0 else 100.0)
    if hi <= lo:
        hi = lo + 1.0
    return lo, hi


def spark_points(hist, x0, y0, x1, y1):
    """History -> flat [x, y, ...] canvas coordinates inside the box (empty when fewer than 2 samples)."""
    if len(hist) < 2:
        return []
    t0, t1 = hist[0][0], hist[-1][0]
    vs = [v for _t, v in hist]
    lo, hi = min(vs), max(vs)
    if hi == lo:
        lo, hi = lo - 1, hi + 1
    span_t = (t1 - t0) or 1.0
    pts = []
    for t, v in hist:
        pts += [x0 + (t - t0) / span_t * (x1 - x0), y1 - (v - lo) / (hi - lo) * (y1 - y0)]
    return pts


def alarm_points(rules_active):
    """Active alarm rules -> {(source, point)} ('*' rules mark every point of the source)."""
    return {(r.device or "", r.point) for r in rules_active}


def in_alarm(widget, marks):
    return (widget["source"], widget["point"]) in marks or (widget["source"], "*") in marks
