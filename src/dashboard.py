"""Dashboard (Tools > Dashboard, Ctrl+D): a page of widgets (big value, gauge, bar, lamp, sparkline) that show points
of the main window poll and of the Devices window side by side. No polling of its own: it shows what the app already
reads (MasterApp.feed). Pure logic only (no Tk) so it can be tested and reused: layout, colours, value formatting."""
import collections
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
MAX_WIDGETS = 64
MAX_COLUMNS = 8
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
DASH_DEFAULT = {"columns": 3, "tile_h": 150, "page": THEMES[DEFAULT_THEME]["page"], "widgets": []}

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


def norm_dashboard(d):
    """Raw JSON -> (dashboard with every key present, [warnings]). Bad widgets are dropped, bad fields defaulted."""
    warn = []
    out = {"columns": DASH_DEFAULT["columns"], "tile_h": DASH_DEFAULT["tile_h"], "page": DASH_DEFAULT["page"],
           "widgets": []}
    if not isinstance(d, dict):
        if d is not None:
            warn.append("dashboard: not an object - empty dashboard used")
        return out, warn
    try:
        c = int(d.get("columns", out["columns"]))
        out["columns"] = c if 1 <= c <= MAX_COLUMNS else out["columns"]
    except (TypeError, ValueError):
        warn.append("dashboard.columns: bad value ignored")
    try:
        h = int(d.get("tile_h", out["tile_h"]))
        out["tile_h"] = min(max(h, 80), 400)
    except (TypeError, ValueError):
        warn.append("dashboard.tile_h: bad value ignored")
    out["page"] = norm_color(d.get("page"), out["page"])
    seen = set()
    for i, raw in enumerate((d.get("widgets") or [])[:MAX_WIDGETS] if isinstance(d.get("widgets"), list) else []):
        w, errs = validate_widget(raw)
        if w is None or "point" in errs:
            warn.append(f"dashboard widget {i + 1}: " + "; ".join(f"{k} {v}" for k, v in errs.items()) + " - skipped")
            continue
        if errs:
            warn.append(f"dashboard widget {i + 1}: " + "; ".join(f"{k} {v}" for k, v in errs.items())
                        + " - default used")
        if not w["id"] or w["id"] in seen:
            w["id"] = next_id(seen)
        seen.add(w["id"])
        out["widgets"].append(w)
    return out, warn


def next_id(taken):
    i = 1
    while f"w{i}" in taken:
        i += 1
    return f"w{i}"


def apply_theme(dash, theme, keep_custom=False):
    """Recolour the page and every widget with a theme (in place). Returns dash."""
    t = THEMES.get(theme)
    if t is None:
        raise ValueError(f"unknown theme {theme!r}")
    dash["page"] = t["page"]
    for w in dash["widgets"]:
        w["colors"] = theme_colors(theme)
    return dash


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
