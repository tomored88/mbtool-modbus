"""AI dashboard bridge: lets an AI client (MCP tools, in any process) propose dashboard pages that the owner approves
in the mbtool window. No Tk here. The two sides only share files in a folder next to the settings file:

  context.json          written by the window every few seconds: the sources and points it can show, the current
                        dashboard, and a time stamp (an old time stamp = the window is not running)
  proposals/<id>.json   written by an MCP tool: a dashboard change ('add', 'replace_pages' or 'replace'); the window
                        asks the owner, applies it or not, and writes the answer back into the same file

The AI never edits the settings: every change goes through the owner's Apply / Decline."""
import json
import os
import re
import secrets
import time

import dashboard as dash

DIR_NAME = "ai_dashboard"
CONTEXT_FRESH_S = 15.0     # a context older than this means the mbtool window is not running
EXPIRE_S = 600.0           # a proposal nobody answered within this time is dropped
KEEP_S = 86400.0           # answered proposal files are removed after a day
MODES = ("add", "replace_pages", "replace")
MODE_TEXT = {"add": "add as new pages", "replace_pages": "replace the pages with the same names (others are added)",
             "replace": "replace the WHOLE dashboard"}
_ID = re.compile(r"[0-9]{10}-[0-9a-f]{6}")


def bridge_dir(settings_path):
    return os.path.join(os.path.dirname(os.path.abspath(settings_path)), DIR_NAME)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


# ---------- context (written by the window) ----------
def write_context(d, sources, dashboard, now=None):
    """sources: [{'source', 'label', 'page_name', 'points': [point dicts as in dashboard.suggest_widget]}]."""
    _write_json(os.path.join(d, "context.json"),
                {"updated": time.time() if now is None else now, "open": True, "sources": sources,
                 "dashboard": dashboard})


def close_context(d):
    ctx = read_context(d)
    if ctx is not None:
        ctx["open"] = False
        _write_json(os.path.join(d, "context.json"), ctx)


def read_context(d):
    return _read_json(os.path.join(d, "context.json"))


def context_fresh(ctx, now=None):
    now = time.time() if now is None else now
    return bool(ctx) and ctx.get("open", False) and 0 <= now - float(ctx.get("updated", 0)) <= CONTEXT_FRESH_S


def find_source(ctx, name):
    """A source of the context by id ('' = main window), label ('Main window') or page name; None if unknown."""
    name = str(name or "").strip()
    for s in ctx.get("sources", []):
        if name.lower() in (s["source"].lower(), s.get("label", "").lower(), s.get("page_name", "").lower()):
            return s
    return None


# ---------- checking pages an AI wrote ----------
def check_pages(raw_pages, ctx):
    """Pages written by an AI -> (pages ready for dashboard.merge_pages, [errors], [notes]).
    Each page: {'name', 'columns'?, 'tile_h'? (80..400 or Small/Medium/Large/Huge), 'theme'?, 'page'? (#rrggbb),
    'widgets': [{'source', 'point', 'type'?, 'title'?, ...dashboard widget fields}]}. A point may be given by key or
    label; unit and Min / Max come from the preset when left out. Any error rejects the whole proposal."""
    errs, notes, out = [], [], []
    heights = {"small": 110, "medium": 150, "large": 200, "huge": 280}
    if not isinstance(raw_pages, list) or not raw_pages:
        return [], ["pages: give a list with at least one page"], []
    if len(raw_pages) > dash.MAX_PAGES:
        errs.append(f"pages: at most {dash.MAX_PAGES}")
    names = set()
    for pi, rp in enumerate(raw_pages[:dash.MAX_PAGES]):
        where = f"page {pi + 1}"
        if not isinstance(rp, dict):
            errs.append(f"{where}: not an object")
            continue
        name = str(rp.get("name") or "").strip()[:40]
        if not name:
            errs.append(f"{where}: needs a name")
            name = f"Page {pi + 1}"
        where = f"page '{name}'"
        if name.lower() in names:
            errs.append(f"{where}: the name is used twice")
        names.add(name.lower())
        theme = rp.get("theme") or dash.DEFAULT_THEME
        if theme not in dash.THEMES:
            errs.append(f"{where}: unknown theme {theme!r} (use one of {', '.join(dash.THEMES)})")
            theme = dash.DEFAULT_THEME
        pg = dash.new_page(name, theme)
        try:
            c = int(rp.get("columns", 0) or 0)
            if c and not 1 <= c <= dash.MAX_COLUMNS:
                raise ValueError
        except (TypeError, ValueError):
            errs.append(f"{where}: columns must be 1..{dash.MAX_COLUMNS}")
            c = 0
        th = rp.get("tile_h", "")
        if isinstance(th, str) and th.strip().lower() in heights:
            pg["tile_h"] = heights[th.strip().lower()]
        elif th not in ("", None):
            try:
                pg["tile_h"] = min(max(int(th), 80), 400)
            except (TypeError, ValueError):
                errs.append(f"{where}: tile_h must be 80..400 or Small / Medium / Large / Huge")
        if rp.get("page") not in (None, ""):
            col = dash.norm_color(rp.get("page"), None)
            if col is None:
                errs.append(f"{where}: page colour must be #rrggbb")
            else:
                pg["page"] = col
        widgets = rp.get("widgets")
        if not isinstance(widgets, list) or not widgets:
            errs.append(f"{where}: widgets must be a list with at least one widget")
            widgets = []
        if len(widgets) > dash.MAX_WIDGETS:
            errs.append(f"{where}: at most {dash.MAX_WIDGETS} widgets per page")
        for wi, raw in enumerate(widgets[:dash.MAX_WIDGETS]):
            ww = f"{where} widget {wi + 1}"
            if not isinstance(raw, dict):
                errs.append(f"{ww}: not an object")
                continue
            src = find_source(ctx, raw.get("source", ""))
            if src is None:
                errs.append(f"{ww}: unknown source {raw.get('source', '')!r} (sources: "
                            + ", ".join(repr(s["label"]) for s in ctx.get("sources", [])) + ")")
                continue
            want = str(raw.get("point", "")).strip()
            pt = next((p for p in src["points"] if want in (str(p["key"]), str(p.get("label", "")))), None)
            if pt is None:
                sample = ", ".join(repr(p["label"]) for p in src["points"][:12])
                errs.append(f"{ww}: {src['label']} has no point {want!r} (some of its points: {sample})")
                continue
            base = dash.suggest_widget(pt, src["source"], theme)
            merged = dict(base, **{k: v for k, v in raw.items() if k not in ("source", "point", "id", "colors")})
            merged["colors"] = dict(base["colors"], **(raw.get("colors") if isinstance(raw.get("colors"), dict)
                                                       else {}))
            if "type" in raw and raw["type"] != base["type"] and raw["type"] in ("gauge", "bar") \
                    and "min" not in raw and "max" not in raw:
                merged["min"], merged["max"] = (f"{pt['min']:g}", f"{pt['max']:g}") \
                    if isinstance(pt.get("min"), (int, float)) and isinstance(pt.get("max"), (int, float)) else ("", "")
            w, werr = dash.validate_widget(merged, theme)
            if werr:
                errs.append(f"{ww} ({want}): " + "; ".join(f"{k} {v}" for k, v in werr.items()))
                continue
            pg["widgets"].append(w)
        pg["columns"] = c or dash.auto_columns(len(pg["widgets"]))
        out.append(pg)
    return out, errs, notes


# ---------- proposals ----------
def _pdir(d):
    return os.path.join(d, "proposals")


def new_proposal(d, mode, pages, note="", via="mcp", now=None):
    """Store a checked proposal; returns its id. The window shows it to the owner."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    now = time.time() if now is None else now
    pid = f"{int(now):010d}-{secrets.token_hex(3)}"
    _write_json(os.path.join(_pdir(d), pid + ".json"),
                {"id": pid, "created": now, "mode": mode, "note": str(note or "")[:500], "via": via,
                 "pages": pages, "status": "pending", "detail": "", "answered": None})
    return pid


def read_proposal(d, pid):
    if not isinstance(pid, str) or not _ID.fullmatch(pid):
        return None
    return _read_json(os.path.join(_pdir(d), pid + ".json"))


def answer(d, pid, status, detail="", now=None):
    p = read_proposal(d, pid)
    if p is None:
        return False
    p.update(status=status, detail=str(detail)[:300], answered=time.time() if now is None else now)
    _write_json(os.path.join(_pdir(d), pid + ".json"), p)
    return True


def pending(d, now=None):
    """Proposals waiting for the owner, oldest first; expired ones are marked 'expired', old answered files removed."""
    now = time.time() if now is None else now
    out = []
    try:
        names = sorted(os.listdir(_pdir(d)))
    except OSError:
        return out
    for n in names:
        if not n.endswith(".json"):
            continue
        path = os.path.join(_pdir(d), n)
        p = _read_json(path)
        if p is None:
            continue
        age = now - float(p.get("created", 0))
        if p.get("status") == "pending":
            if age > EXPIRE_S:
                answer(d, p["id"], "expired", "nobody answered in mbtool within 10 minutes", now)
            else:
                out.append(p)
        elif age > KEEP_S:
            try:
                os.remove(path)
            except OSError:
                pass
    return out


def wait_answer(d, pid, wait_s, poll=0.25):
    """Wait up to wait_s seconds for the owner's answer; returns the proposal as it is then."""
    end = time.time() + max(0.0, float(wait_s))
    p = read_proposal(d, pid)
    while p is not None and p.get("status") == "pending" and time.time() < end:
        time.sleep(poll)
        p = read_proposal(d, pid)
    return p


def summary(pages):
    """'Meter 1 (12: 2 lamps, 10 big values); ...' for messages and the approval window."""
    parts = []
    for pg in pages:
        n = dash.count_types([pg])
        kinds = ", ".join(f"{n[t]} {dash.TYPE_LABELS[t].split(' (')[0].lower()}{'s' if n[t] != 1 else ''}"
                          for t in dash.TYPES if n.get(t))
        parts.append(f"{pg['name']} ({len(pg['widgets'])}: {kinds})" if kinds else f"{pg['name']} (empty)")
    return "; ".join(parts)
