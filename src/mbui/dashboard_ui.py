"""Tools > Dashboard (Ctrl+D): tiles with big values, gauges, bars, lamps and sparklines, colours per widget."""
from .common import *  # noqa: F401,F403 - shared imports, settings, constants and helpers
import dashboard as dash

try:
    from tkinter import colorchooser, messagebox, simpledialog
except ImportError:  # the CLI works without Tk
    colorchooser = messagebox = simpledialog = None

ROTATE_LABELS = {0: "Off", 5: "5 s", 10: "10 s", 15: "15 s", 30: "30 s", 60: "60 s"}

TILE_HEIGHTS = {"Small": 110, "Medium": 150, "Large": 200, "Huge": 280}


def _mix(a, b, f):
    """Colour between a (f=0) and b (f=1)."""
    a, b = dash.norm_color(a, "#000000"), dash.norm_color(b, "#000000")
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(ca, cb))


class TileFonts:
    """Fonts cached by (pixel size, bold)."""

    def __init__(self, root):
        self.root, self.cache = root, {}
        self.family = tkfont.nametofont("TkDefaultFont").actual("family")

    def fit(self, text, maxw, px, bold=True):
        """Largest font up to px pixels whose text is no wider than maxw."""
        f = self.get(px, bold)
        while f.measure(text) > maxw and px > 8:
            px *= 0.9
            f = self.get(px, bold)
        return f

    def get(self, px, bold=False):
        px = max(7, int(px))
        key = (px, bold)
        f = self.cache.get(key)
        if f is None:
            f = self.cache[key] = tkfont.Font(root=self.root, family=self.family, size=-px,
                                              weight="bold" if bold else "normal")
        return f


def draw_tile(cv, box, w, st, fonts, selected=False, tag="tile"):
    """Draw one widget on a canvas inside box (x0, y0, x1, y1) from its tile_state()."""
    x0, y0, x1, y1 = box
    c = w["colors"]
    W, H = x1 - x0, y1 - y0
    fs = dash.FONT_SCALE.get(w["font"], 1.0)
    alarm = st["alarm"]
    dim = st["status"] in ("stale", "error", "none")
    vcol = c["alarm"] if alarm else (_mix(c["value"], c["bg"], 0.55) if dim else c["value"])
    cv.create_rectangle(x0, y0, x1, y1, fill=c["bg"], outline=c["alarm"] if alarm else c["bg"],
                        width=3 if alarm else 1, tags=tag)
    if selected:
        cv.create_rectangle(x0 - 3, y0 - 3, x1 + 3, y1 + 3, outline=c["accent"], width=2, dash=(4, 3), tags=tag)
    pad = max(6, H * 0.07)
    tf = fonts.get(min(H * 0.13, 20) * min(fs, 1.3))
    title = st["title"]
    maxw = W - 2 * pad - 60
    if tf.measure(title) > maxw:  # cut, and always show that it was cut
        while len(title) > 1 and tf.measure(title + "…") > maxw:
            title = title[:-1]
        title = title.rstrip() + "…"
    cv.create_text(x0 + pad, y0 + pad, text=title, anchor="nw", fill=c["title"], font=tf, tags=tag)
    flag = {"stale": "stale", "error": "no reply", "none": "no data"}.get(st["status"])
    if alarm:
        flag = "ALARM"
    if flag:
        cv.create_text(x1 - pad, y0 + pad, text=flag, anchor="ne", font=fonts.get(min(H * 0.1, 15), True),
                       fill=c["alarm"] if alarm or st["status"] == "error" else c["title"], tags=tag)
    top = y0 + pad + tf.metrics("linespace")
    unit = st["unit"]
    t = w["type"]
    if t == "value":
        vpx = (y1 - top) * 0.62 * fs
        uf = fonts.get(max(9, vpx * 0.4))
        vf = fonts.fit(st["text"], W - 2 * pad - (uf.measure(" " + unit) if unit else 0), vpx)
        tw = vf.measure(st["text"]) + (uf.measure(" " + unit) if unit else 0)
        cx = x0 + (W - tw) / 2
        cy = (top + y1) / 2 + 2
        cv.create_text(cx, cy, text=st["text"], anchor="w", fill=vcol, font=vf, tags=tag)
        if unit:
            cv.create_text(cx + vf.measure(st["text"]) + uf.measure(" "), cy + vf.metrics("descent") * 0.4,
                           text=unit, anchor="w", fill=c["title"], font=uf, tags=tag)
    elif t == "gauge":
        r = min(W - 2 * pad, (y1 - top - pad) * 1.6) / 2
        cx, cy = (x0 + x1) / 2, top + pad / 2 + r
        cy = min(cy, y1 - pad - r * 0.2)
        th = max(6, r * 0.2)
        box2 = (cx - r + th / 2, cy - r + th / 2, cx + r - th / 2, cy + r - th / 2)
        cv.create_arc(*box2, start=0, extent=180, style="arc", outline=c["track"], width=th, tags=tag)
        if st["frac"] is not None and st["frac"] > 0:
            cv.create_arc(*box2, start=180, extent=-180 * st["frac"], style="arc",
                          outline=c["alarm"] if alarm else c["accent"], width=th, tags=tag)
        vf = fonts.fit(st["text"], r * 1.35, r * 0.45 * fs)
        cv.create_text(cx, cy - vf.metrics("descent"), text=st["text"], anchor="s", fill=vcol, font=vf, tags=tag)
        sf = fonts.get(max(8, min(r * 0.17, 14)))
        if unit:
            cv.create_text(cx, cy + 2, text=unit, anchor="n", fill=c["title"], font=sf, tags=tag)
        if st["lo"] is not None:
            cv.create_text(cx - r + th / 2, cy + 2, text=dash.fmt_number(st["lo"]), anchor="n", fill=c["title"],
                           font=sf, tags=tag)
            cv.create_text(cx + r - th / 2, cy + 2, text=dash.fmt_number(st["hi"]), anchor="n", fill=c["title"],
                           font=sf, tags=tag)
    elif t == "bar":
        bh = max(10, (y1 - top) * 0.22)
        by1 = y1 - pad - fonts.get(12).metrics("linespace")
        by0 = by1 - bh
        cv.create_rectangle(x0 + pad, by0, x1 - pad, by1, fill=c["track"], outline="", tags=tag)
        if st["frac"]:
            cv.create_rectangle(x0 + pad, by0, x0 + pad + (W - 2 * pad) * st["frac"], by1,
                                fill=c["alarm"] if alarm else c["accent"], outline="", tags=tag)
        sf = fonts.get(max(8, min(H * 0.09, 13)))
        if st["lo"] is not None:
            cv.create_text(x0 + pad, by1 + 2, text=dash.fmt_number(st["lo"]), anchor="nw", fill=c["title"], font=sf,
                           tags=tag)
            cv.create_text(x1 - pad, by1 + 2, text=dash.fmt_number(st["hi"]), anchor="ne", fill=c["title"], font=sf,
                           tags=tag)
        txt = st["text"] + (" " + unit if unit else "")
        vf = fonts.fit(txt, W - 2 * pad, (by0 - top) * 0.8 * fs)
        cv.create_text((x0 + x1) / 2, (top + by0) / 2, text=txt, fill=vcol, font=vf, tags=tag)
    elif t == "lamp":
        r = min((y1 - top - pad) * 0.36, W * 0.14)
        cx, cy = x0 + pad + r + 4, (top + y1) / 2
        on = st["on"]
        fill = c["off"] if on is None or not on else c["accent"]
        if alarm and on:
            fill = c["alarm"]
        if on and not dim:
            cv.create_oval(cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25, fill=_mix(fill, c["bg"], 0.65),
                           outline="", tags=tag)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=_mix(fill, c["bg"], 0.5) if dim else fill,
                       outline=_mix(fill, "#000000", 0.25), width=2, tags=tag)
        vf = fonts.fit(st["text"], x1 - (cx + r * 1.4 + pad) - pad, r * 1.1 * fs)
        cv.create_text(cx + r * 1.4 + pad, cy, text=st["text"], anchor="w", fill=vcol, font=vf, tags=tag)
    elif t == "spark":
        txt = st["text"] + (" " + unit if unit else "")
        vf = fonts.fit(txt, W - 2 * pad, H * 0.2 * fs)
        cv.create_text(x1 - pad, top, text=txt, anchor="ne", fill=vcol, font=vf, tags=tag)
        gy0 = top + vf.metrics("linespace") + 2
        cv.create_line(x0 + pad, y1 - pad, x1 - pad, y1 - pad, fill=c["track"], tags=tag)
        pts = dash.spark_points(st["hist"], x0 + pad, gy0, x1 - pad, y1 - pad - 2)
        if pts:
            cv.create_line(*pts, fill=c["alarm"] if alarm else c["accent"], width=2, tags=tag)


class DashboardWindow:
    """Tiles of live values from the main window poll and the devices. Click = select, double-click = edit."""

    def __init__(self, app):
        self.app, s = app, app.s
        self.s = s
        self.w = w = tk.Toplevel(app.root)
        w.title("mbtool - Dashboard")
        help_key(w, "dashboard")
        w.geometry(f"{int(1180 * s)}x{int(660 * s)}")  # wide enough for the whole toolbar
        w.minsize(int(560 * s), int(360 * s))
        w.protocol("WM_DELETE_WINDOW", self.close)
        self.sel = None
        self.rects = []
        self.fonts = TileFonts(app.root)
        self.job = None
        self.last_switch = time.time()
        self.view = None          # None = editing; "full" / "window" = view mode (no toolbar, no editing)
        self.view_hint_until = 0.0
        self.tb = tb = ttk.Frame(w, padding=(8, 6))
        tb.pack(fill="x")

        def btn(text, cmd, tip, width=None):
            b = ttk.Button(tb, text=text, command=cmd, width=width)
            b.pack(side="left", padx=(0, 4))
            Tooltip(b, tip)
            return b

        btn("Add...", self.add, "Add a big value, gauge, bar, lamp or sparkline")
        btn("Auto build...", self.auto_build, "Make pages of widgets from the points of the main window\n"
                                              "and the devices: one page per device")
        self.b_edit = btn("Edit...", self.edit, "Edit the selected widget: point, type, text and colours\n"
                                                "(or double-click it; right-click for Duplicate)")
        self.b_del = btn("Remove", self.remove, "Remove the selected widget   (Delete)")
        self.b_left = btn("◀", lambda: self.move(-1), "Move the selected widget earlier   (Ctrl+Left)", 3)
        self.b_right = btn("▶", lambda: self.move(1), "Move the selected widget later   (Ctrl+Right)", 3)
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Label(tb, text="Columns:").pack(side="left", padx=(0, 4))
        self.colvar = tk.StringVar()
        sp = ttk.Spinbox(tb, from_=1, to=dash.MAX_COLUMNS, width=3, textvariable=self.colvar, state="readonly",
                         command=self._layout_changed)
        sp.pack(side="left")
        ttk.Label(tb, text="Tiles:").pack(side="left", padx=(10, 4))
        self.hvar = tk.StringVar()
        cbh = ttk.Combobox(tb, textvariable=self.hvar, values=list(TILE_HEIGHTS), width=7, state="readonly")
        cbh.pack(side="left")
        cbh.bind("<<ComboboxSelected>>", lambda e: self._layout_changed())
        Tooltip(cbh, "Tile height")
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Label(tb, text="Theme:").pack(side="left", padx=(0, 4))
        self.themevar = tk.StringVar(value=dash.DEFAULT_THEME)
        cbt = ttk.Combobox(tb, textvariable=self.themevar, values=list(dash.THEMES), width=11, state="readonly")
        cbt.pack(side="left")
        bt = ttk.Button(tb, text="Apply to all", command=self.apply_theme)
        bt.pack(side="left", padx=(4, 0))
        Tooltip(bt, "Recolour this page and EVERY widget on it with this theme\n(colours you set per widget are replaced)")
        self.b_page = ttk.Button(tb, text="Page...", command=self.page_color)
        self.b_page.pack(side="left", padx=(4, 0))
        Tooltip(self.b_page, "Background colour of the page behind the tiles")
        add_help_button(app, w, "dashboard", parent=tb, side="right")
        self.sep = ttk.Separator(w)
        self.sep.pack(fill="x")
        # page tabs
        self.pf = pf = ttk.Frame(w, padding=(8, 4, 8, 4))
        pf.pack(fill="x")
        self.tabs = ttk.Frame(pf)
        self.tabs.pack(side="left")
        self.b_addpage = ttk.Button(pf, text="+", width=3, command=self.add_page)
        self.b_addpage.pack(side="left", padx=(4, 0))
        Tooltip(self.b_addpage, "New page.\nDouble-click a page tab to rename it, right-click for more\n"
                                "(Ctrl+PgUp / Ctrl+PgDn switch pages)")
        bv = ttk.Button(pf, text="View mode", command=lambda: self.set_view("full"))
        bv.pack(side="right", padx=(10, 0))
        Tooltip(bv, "Full screen with only the tiles: no toolbar, no editing   (F11)\nEsc goes back")
        self.rotvar = tk.StringVar()
        cbr = ttk.Combobox(pf, textvariable=self.rotvar, values=list(ROTATE_LABELS.values()), width=6,
                           state="readonly")
        cbr.pack(side="right")
        cbr.bind("<<ComboboxSelected>>", lambda e: self._rotate_changed())
        Tooltip(cbr, "Show the pages one after another (for a screen left running on site).\n"
                     "Stops while a widget is being edited.")
        ttk.Label(pf, text="Switch pages every:").pack(side="right", padx=(0, 4))
        self.pagevar = tk.IntVar(value=0)
        self.tab_btns = []
        self.body = body = ttk.Frame(w)
        body.pack(fill="both", expand=True)
        self.cv = tk.Canvas(body, highlightthickness=0)
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=vsb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")
        self.vsb = vsb
        self.l_msg = ttk.Label(w, text="", style="SInfo.TLabel")
        self.l_msg.pack(fill="x", padx=10, pady=(2, 4))
        self.cv.bind("<Configure>", lambda e: self.draw())
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Double-Button-1>", self._dclick)
        self.cv.bind("<Button-3>", self._menu)
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        w.bind("<Delete>", lambda e: self.remove())
        w.bind("<Return>", lambda e: self.edit())
        w.bind("<Control-Left>", lambda e: self.move(-1))
        w.bind("<Control-Right>", lambda e: self.move(1))
        w.bind("<Control-d>", lambda e: self.close())
        w.bind("<Control-Next>", lambda e: self.goto(self.d["active"] + 1))
        w.bind("<Control-Prior>", lambda e: self.goto(self.d["active"] - 1))
        w.bind("<F11>", lambda e: (self.set_view(None if self.view else "full"), "break")[1])
        w.bind("<Escape>", lambda e: self.set_view(None))
        # view mode: arrow keys / Page Up / Page Down switch pages too
        for key, step in (("<Right>", 1), ("<Next>", 1), ("<Left>", -1), ("<Prior>", -1)):
            w.bind(key, lambda e, step=step: self.goto(self.d["active"] + step, save=False) if self.view else None)
        self.reload()
        self._tick()

    # ----- state -----
    @property
    def d(self):
        return self.app.cfg["dashboard"]

    @property
    def pg(self):
        """The page shown."""
        d = self.d
        d["active"] = min(max(d.get("active", 0), 0), len(d["pages"]) - 1)
        return d["pages"][d["active"]]

    def widget(self, wid):
        return next((x for x in self.pg["widgets"] if x["id"] == wid), None)

    def alive(self):
        try:
            return bool(self.w.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        if self.job:
            try:
                self.w.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.alive():
            self.w.destroy()

    def reload(self):
        """Settings or workspace changed the dashboard (or another page is shown): show it again."""
        self._tabs()
        self.rotvar.set(ROTATE_LABELS.get(self.d["rotate_s"], "Off"))
        self.colvar.set(str(self.pg["columns"]))
        h = self.pg["tile_h"]
        self.hvar.set(min(TILE_HEIGHTS, key=lambda k: abs(TILE_HEIGHTS[k] - h)))
        ws = self.pg["widgets"]
        theme = (next((n for n, t in dash.THEMES.items() if t["bg"] == ws[0]["colors"]["bg"]), None) if ws else None) \
            or next((n for n, t in dash.THEMES.items() if t["page"] == self.pg["page"]), None)
        if theme:
            self.themevar.set(theme)  # the theme the page uses, so 'Add widget' starts in matching colours
        if self.sel and not self.widget(self.sel):
            self.sel = None
        self.draw()

    def _save(self, msg=None):
        self.app.set_dashboard(self.d, redraw=False)
        self._buttons()
        self.draw()
        if msg:
            self.l_msg.configure(text=msg)

    def _layout_changed(self):
        try:
            self.pg["columns"] = min(max(int(self.colvar.get()), 1), dash.MAX_COLUMNS)
        except ValueError:
            pass
        self.pg["tile_h"] = TILE_HEIGHTS.get(self.hvar.get(), self.pg["tile_h"])
        self._save()

    # ----- pages -----
    def _tabs(self):
        """Rebuild the page tabs."""
        for b in self.tab_btns:
            b.destroy()
        self.tab_btns = []
        for i, pg in enumerate(self.d["pages"]):
            n = len(pg["widgets"])
            b = ttk.Radiobutton(self.tabs, text=f"{pg['name']}  ({n})", value=i, variable=self.pagevar,
                                style="Toolbutton", command=lambda i=i: self.goto(i))
            b.pack(side="left", padx=(0, 2))
            b.bind("<Double-Button-1>", lambda e, i=i: self.rename_page(i))
            b.bind("<Button-3>", lambda e, i=i: self._page_menu(e, i))
            self.tab_btns.append(b)
        self.pagevar.set(self.d["active"])
        self.b_addpage.configure(state="normal" if len(self.d["pages"]) < dash.MAX_PAGES else "disabled")

    def _page_menu(self, e, i):
        self.goto(i)
        m = tk.Menu(self.w, tearoff=0)
        m.add_command(label="Rename...", command=lambda: self.rename_page(i))
        m.add_command(label="Duplicate page", command=lambda: self.add_page(copy_of=i))
        m.add_command(label="Move left", command=lambda: self.move_page(i, -1))
        m.add_command(label="Move right", command=lambda: self.move_page(i, 1))
        m.add_separator()
        m.add_command(label="Delete page", command=lambda: self.delete_page(i),
                      state="normal" if len(self.d["pages"]) > 1 else "disabled")
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def goto(self, i, save=True):
        """Show page i (wraps around)."""
        n = len(self.d["pages"])
        i %= n
        if i != self.d["active"]:
            self.d["active"] = i
            self.sel = None
            self.cv.yview_moveto(0)
        self.last_switch = time.time()
        if save:
            self._save()
        self.reload()

    def add_page(self, name=None, copy_of=None):
        """New empty page (or a copy of page copy_of) after the current one; returns its index or None."""
        d = self.d
        if len(d["pages"]) >= dash.MAX_PAGES:
            self.l_msg.configure(text=f"A dashboard holds at most {dash.MAX_PAGES} pages")
            return None
        taken = {p["name"].lower() for p in d["pages"]}
        if copy_of is not None:
            pg = json.loads(json.dumps(d["pages"][copy_of]))
            ids = dash.all_ids(d)
            for w in pg["widgets"]:
                w["id"] = dash.next_id(ids)
                ids.add(w["id"])
            pg["name"] = dash.unique_name(name or pg["name"] + " copy", taken)
        else:
            pg = dash.new_page(dash.unique_name(name or f"Page {len(d['pages']) + 1}", taken), self.themevar.get())
            pg["columns"], pg["tile_h"] = self.pg["columns"], self.pg["tile_h"]
            pg["page"] = self.pg["page"]  # a new page looks like the one shown
        i = d["active"] + 1
        d["pages"].insert(i, pg)
        d["active"] = i
        self.sel = None
        self._save(f"Page '{pg['name']}' added")
        self.reload()
        return i

    def rename_page(self, i, name=None):
        """Rename page i; name=None asks for it. Returns False for an empty or duplicate name."""
        pages = self.d["pages"]
        if name is None:
            if simpledialog is None:
                return False
            name = simpledialog.askstring("Rename page", "Page name:", initialvalue=pages[i]["name"], parent=self.w)
            if name is None:
                return False
        name = name.strip()[:40]
        if not name:
            self.l_msg.configure(text="A page needs a name")
            return False
        if any(k != i and p["name"].lower() == name.lower() for k, p in enumerate(pages)):
            self.l_msg.configure(text=f"There is already a page called '{name}'")
            return False
        pages[i]["name"] = name
        self._save()
        self.reload()
        return True

    def delete_page(self, i, confirm=True):
        pages = self.d["pages"]
        if len(pages) <= 1:
            return False
        pg = pages[i]
        if confirm and pg["widgets"] and messagebox is not None and not messagebox.askyesno(
                "Delete page", f"Delete page '{pg['name']}' and its {len(pg['widgets'])} widgets?", parent=self.w):
            return False
        del pages[i]
        self.d["active"] = min(i, len(pages) - 1)
        self.sel = None
        self._save(f"Page '{pg['name']}' deleted")
        self.reload()
        return True

    def move_page(self, i, step):
        pages = self.d["pages"]
        j = i + step
        if not 0 <= j < len(pages):
            return
        pages[i], pages[j] = pages[j], pages[i]
        self.d["active"] = j
        self._save()
        self.reload()

    def move_to_page(self, target):
        """Move the selected widget to page target."""
        if not self.sel:
            return False
        name = self.d["pages"][target]["name"] if 0 <= target < len(self.d["pages"]) else ""
        if not dash.move_to_page(self.d, self.sel, target):
            self.l_msg.configure(text=f"Not moved: page '{name}' is full" if name else "Not moved")
            return False
        self.sel = None
        self._save(f"Widget moved to page '{name}'")
        self.reload()
        return True

    def _rotate_changed(self):
        lab = {v: k for k, v in ROTATE_LABELS.items()}
        self.d["rotate_s"] = lab.get(self.rotvar.get(), 0)
        self.last_switch = time.time()
        self._save()

    def _rotate_due(self, now):
        r = self.d.get("rotate_s", 0)
        if not r or len(self.d["pages"]) < 2 or now - self.last_switch < r:
            return False
        try:
            if self.w.grab_current() is not None:  # a widget dialog is open
                return False
        except (tk.TclError, KeyError):
            pass
        return True

    def _buttons(self):
        if self.tab_btns and len(self.tab_btns) == len(self.d["pages"]):
            for b, pg in zip(self.tab_btns, self.d["pages"]):
                b.configure(text=f"{pg['name']}  ({len(pg['widgets'])})")
        st = "normal" if self.sel else "disabled"
        for b in (self.b_edit, self.b_del, self.b_left, self.b_right):
            b.configure(state=st)

    # ----- drawing -----
    def _tick(self):
        self.job = None
        if not self.alive():
            return
        if self._rotate_due(time.time()):
            self.goto(self.d["active"] + 1, save=False)  # rotation does not rewrite the settings every few seconds
        self.draw()
        self.job = self.w.after(500, self._tick)

    def draw(self):
        if not self.alive():
            return
        cv = self.cv
        cv.delete("all")
        page = self.pg["page"]
        cv.configure(bg=page)
        width = max(cv.winfo_width(), 100)
        th = int(self.pg["tile_h"] * self.s)
        self.rects, total = dash.layout(self.pg["widgets"], self.pg["columns"], width, th,
                                        gap=int(10 * self.s), pad=int(12 * self.s))
        cv.configure(scrollregion=(0, 0, width, max(total, cv.winfo_height())))
        marks = dash.alarm_points(self.app.alarms.active())
        now = time.time()
        for wid, x0, y0, x1, y1 in self.rects:
            wd = self.widget(wid)
            st = dash.tile_state(wd, self.app.dash_data, dash.in_alarm(wd, marks), now=now)
            draw_tile(cv, (x0, y0, x1, y1), wd, st, self.fonts, selected=wid == self.sel)
        fg = dash.readable_on(page)
        hgt = max(cv.winfo_height(), 200)
        if not self.pg["widgets"]:
            cv.create_text(width / 2, hgt / 2, fill=fg, justify="center", font=self.fonts.get(16 * self.s),
                           text="No widgets on this page." if self.view else
                           "No widgets yet.\nClick 'Auto build...' to make pages from the points that mbtool reads,\n"
                           "or 'Add...' (or double-click here) to choose a point of the main window\n"
                           "or of a device (Devices window, F11) yourself.\n\n"
                           "The dashboard shows what mbtool already reads: it adds no polling.")
        if self.view:
            small = self.fonts.get(12 * self.s)
            y = cv.canvasy(cv.winfo_height()) - 6 * self.s

            def note(x, anchor, text, fade):
                t = cv.create_text(x, y, anchor=anchor, fill=_mix(fg, page, fade), font=small, text=text)
                x0, y0, x1, y1 = cv.bbox(t)
                cv.tag_lower(cv.create_rectangle(x0 - 6, y0 - 3, x1 + 6, y1 + 3, fill=page, outline=""), t)

            if len(self.d["pages"]) > 1:  # which page is shown, bottom right
                note(width - 10 * self.s, "se", f"{self.pg['name']}   {self.d['active'] + 1} / {len(self.d['pages'])}",
                     0.45)
            if time.time() < self.view_hint_until:
                note(10 * self.s, "sw", "View mode - Esc to go back, right-click for pages"
                     + (", ← → to switch" if len(self.d["pages"]) > 1 else ""), 0.3)
        self._buttons()

    # ----- view mode -----
    def set_view(self, mode):
        """mode None = normal (toolbar, editing); 'full' = full screen with only the tiles; 'window' = only the
        tiles in this window. The view mode is not saved: the dashboard always opens ready to edit."""
        if mode == self.view or not self.alive():
            return
        if self.view is None:  # leaving edit mode: hide every control
            for wdg in (self.tb, self.sep, self.pf, self.l_msg, self.vsb):
                wdg.pack_forget()
        if mode is None:
            self.tb.pack(fill="x", before=self.body)
            self.sep.pack(fill="x", before=self.body)
            self.pf.pack(fill="x", before=self.body)
            self.vsb.pack(side="left", fill="y")
            self.l_msg.pack(fill="x", padx=10, pady=(2, 4))
        try:
            self.w.attributes("-fullscreen", mode == "full")
        except tk.TclError:
            pass
        self.view = mode
        self.sel = None
        self.view_hint_until = time.time() + 4 if mode else 0.0
        if mode:
            self.w.focus_force()
        self.draw()

    # ----- mouse -----
    def _xy(self, e):
        return self.cv.canvasx(e.x), self.cv.canvasy(e.y)

    def _click(self, e):
        if self.view:  # view mode: tiles cannot be selected or edited
            return
        self.sel = dash.hit(self.rects, *self._xy(e))
        self.draw()

    def _dclick(self, e):
        if self.view:
            return
        self._click(e)
        if self.sel:
            self.edit()
        else:
            self.add()

    def _menu(self, e):
        if self.view:
            m = tk.Menu(self.w, tearoff=0)
            for i, pg in enumerate(self.d["pages"]):
                m.add_radiobutton(label=pg["name"], value=i, variable=self.pagevar,
                                  command=lambda i=i: self.goto(i, save=False))
            m.add_separator()
            m.add_command(label="Full screen" if self.view == "window" else "In a window",
                          command=lambda: self.set_view("full" if self.view == "window" else "window"))
            m.add_command(label="Exit view mode   (Esc)", command=lambda: self.set_view(None))
            try:
                m.tk_popup(e.x_root, e.y_root)
            finally:
                m.grab_release()
            return
        self._click(e)
        m = tk.Menu(self.w, tearoff=0)
        if self.sel:
            m.add_command(label="Edit...", command=self.edit)
            m.add_command(label="Duplicate", command=self.duplicate)
            m.add_command(label="Move earlier", command=lambda: self.move(-1))
            m.add_command(label="Move later", command=lambda: self.move(1))
            pm = tk.Menu(m, tearoff=0)
            for i, pg in enumerate(self.d["pages"]):
                pm.add_command(label=pg["name"], command=lambda i=i: self.move_to_page(i),
                               state="disabled" if i == self.d["active"] else "normal")
            pm.add_separator()
            pm.add_command(label="New page", command=self._move_to_new_page)
            m.add_cascade(label="Move to page", menu=pm)
            m.add_separator()
            m.add_command(label="Remove", command=self.remove)
            m.add_separator()
        m.add_command(label="Add widget...", command=self.add)
        m.add_command(label="Auto build...", command=self.auto_build)
        m.add_command(label="Page colour...", command=self.page_color)
        m.add_command(label="New page", command=self.add_page)
        m.add_separator()
        m.add_command(label="View mode, full screen   (F11)", command=lambda: self.set_view("full"))
        m.add_command(label="View mode in this window", command=lambda: self.set_view("window"))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _move_to_new_page(self):
        wid, cur = self.sel, self.d["active"]
        i = self.add_page()
        if i is not None and wid:
            self.d["active"] = cur
            self.sel = wid
            self.move_to_page(i)
            self.goto(i)

    # ----- actions -----
    def auto_build(self):
        if self.view:
            return None
        return AutoBuildDialog(self)

    def add(self):
        if self.view:
            return None
        if len(self.pg["widgets"]) >= dash.MAX_WIDGETS:
            self.l_msg.configure(text=f"A page holds at most {dash.MAX_WIDGETS} widgets - add a page (+)")
            return None
        base = self.widget(self.sel) if self.sel else None
        w = dash.new_widget(theme=self.themevar.get(), source=base["source"] if base else "")
        if base:
            w["colors"] = dict(base["colors"])  # a new widget looks like the selected one
        return WidgetDialog(self, w, new=True)

    def edit(self):
        if self.view:
            return None
        w = self.widget(self.sel) if self.sel else None
        if w is None:
            return None
        return WidgetDialog(self, json.loads(json.dumps(w)), new=False)

    def commit(self, w, new):
        """WidgetDialog saved a valid widget."""
        ws = self.pg["widgets"]
        if new:
            w["id"] = dash.next_id(dash.all_ids(self.d))
            i = next((k + 1 for k, x in enumerate(ws) if x["id"] == self.sel), len(ws))
            ws.insert(i, w)
        else:
            for k, x in enumerate(ws):
                if x["id"] == w["id"]:
                    ws[k] = w
        self.sel = w["id"]
        self._save(("Added" if new else "Saved") + f" '{w['title'] or w['point']}'")

    def duplicate(self):
        w = self.widget(self.sel) if self.sel else None
        if w is None or len(self.pg["widgets"]) >= dash.MAX_WIDGETS:
            return
        c = json.loads(json.dumps(w))
        self.commit(c, new=True)

    def remove(self):
        if not self.sel or self.view:
            return
        w = self.widget(self.sel)
        self.pg["widgets"] = [x for x in self.pg["widgets"] if x["id"] != self.sel]
        self.sel = None
        self._save(f"Removed '{w['title'] or w['point']}'" if w else None)

    def move(self, step):
        ws = self.pg["widgets"]
        i = next((k for k, x in enumerate(ws) if x["id"] == self.sel), None)
        if i is None or not 0 <= i + step < len(ws):
            return
        ws[i], ws[i + step] = ws[i + step], ws[i]
        self._save()

    def apply_theme(self):
        dash.apply_theme(self.pg, self.themevar.get())
        self._save(f"Theme '{self.themevar.get()}' applied to page '{self.pg['name']}' and every widget on it")

    def page_color(self):
        c = ask_color(self.w, self.pg["page"], "Page colour")
        if c:
            self.pg["page"] = c
            self._save()


class AutoBuildDialog:
    """Dashboard > Auto build: pages of widgets made from the points of the main window and the devices.
    The widget type comes from the point (on/off -> lamp, % -> bar, min and max known -> gauge, else big value)."""

    def __init__(self, win):
        self.win, self.app = win, win.app
        s = self.app.s
        self.w = w = tk.Toplevel(win.w)
        w.title("mbtool - Auto build dashboard")
        help_key(w, "dashboard")
        w.transient(win.w)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        f = ttk.Frame(w, padding=(12, 10))
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=int(440 * s), justify="left",
                  text="Makes one page per source from the points mbtool reads. On/off points become lamps, "
                       "% values bars, values with a known Min / Max gauges, the rest big values. "
                       "Edit or remove any widget afterwards.").pack(anchor="w")
        sf = ttk.LabelFrame(f, text="Sources", padding=(8, 4))
        sf.pack(fill="x", pady=(8, 0))
        self.info = {}     # source -> point list
        self.use = {}      # source -> BooleanVar
        for src in self.app.source_names():
            pts = self.app.source_point_info(src)
            if not pts:
                continue
            self.info[src] = pts
            # the main window always lists its registers: ticked only when it reads something (or has a preset)
            self.use[src] = tk.BooleanVar(value=src != "" or bool(self.app.preset) or self.app.state != "off")
            ttk.Checkbutton(sf, variable=self.use[src], command=self.refresh,
                            text=f"{self.app.source_label(src)}  -  {self.app.source_page_name(src) + ', ' if src == '' and self.app.preset else ''}"
                                 f"{len(pts)} points").pack(anchor="w")
        if not self.info:
            ttk.Label(sf, style="Hint.TLabel", wraplength=int(420 * s), justify="left",
                      text="Nothing to build from yet: load a preset or start a poll in the main window, "
                           "or add devices in the Devices window (F11; 'Demo devices' gives a few to try).").pack(
                anchor="w")
        of = ttk.Frame(f)
        of.pack(fill="x", pady=(8, 0))
        self.settings = tk.BooleanVar(value=False)
        cbs = ttk.Checkbutton(of, variable=self.settings, command=self.refresh,
                              text="Include settings and device info (preset groups "
                                   + ", ".join(dash.SETTING_GROUPS) + ")")
        cbs.grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(of, text="Widgets per page:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.per = tk.StringVar(value=str(dash.AUTO_PER_PAGE))
        ttk.Spinbox(of, from_=4, to=dash.MAX_WIDGETS, increment=4, width=4, textvariable=self.per,
                    state="readonly", command=self.refresh).grid(row=1, column=1, sticky="w", padx=(6, 0),
                                                                pady=(6, 0))
        ttk.Label(of, text="Theme:").grid(row=1, column=2, sticky="w", padx=(16, 0), pady=(6, 0))
        self.theme = tk.StringVar(value=win.themevar.get())
        ttk.Combobox(of, textvariable=self.theme, values=list(dash.THEMES), width=12, state="readonly").grid(
            row=1, column=3, sticky="w", padx=(6, 0), pady=(6, 0))
        self.mode = tk.StringVar(value="add")
        ttk.Radiobutton(of, text="Add as new pages", value="add", variable=self.mode, command=self.refresh).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Radiobutton(of, text="Replace the whole dashboard", value="replace", variable=self.mode,
                        command=self.refresh).grid(row=2, column=2, columnspan=2, sticky="w", pady=(6, 0))
        self.l_sum = ttk.Label(f, text="", wraplength=int(440 * s), justify="left")
        self.l_sum.pack(anchor="w", pady=(10, 0))
        bf = ttk.Frame(f)
        bf.pack(anchor="e", pady=(10, 0))
        self.b_ok = ttk.Button(bf, text="Build", command=self.build)
        self.b_ok.pack(side="left")
        ttk.Button(bf, text="Cancel", command=self.close).pack(side="left", padx=(6, 0))
        w.bind("<Escape>", lambda e: self.close())
        w.bind("<Return>", lambda e: self.build())
        self.refresh()
        w.grab_set()

    def pages(self):
        srcs = [{"source": src, "name": self.app.source_page_name(src), "points": pts}
                for src, pts in self.info.items() if self.use[src].get()]
        try:
            per = int(self.per.get())
        except ValueError:
            per = dash.AUTO_PER_PAGE
        return dash.auto_pages(srcs, self.theme.get(), settings=self.settings.get(), per_page=per)

    def refresh(self):
        pages = self.pages()
        n = dash.count_types(pages)
        total = sum(n.values())
        if not total:
            self.l_sum.configure(text="Nothing to build: choose a source" if self.info else "")
            self.b_ok.configure(state="disabled")
            return
        names = {"lamp": "lamp", "gauge": "gauge", "bar": "bar", "value": "big value", "spark": "sparkline"}
        kept = 0 if self.mode.get() == "replace" else len(self.win.d["pages"])
        if kept == 1 and not self.win.d["pages"][0]["widgets"]:
            kept = 0
        room = dash.MAX_PAGES - kept
        txt = (f"Makes {len(pages)} page{'s' if len(pages) != 1 else ''} with {total} widgets: "
               + ", ".join(f"{n[t]} {names[t]}{'s' if n[t] != 1 else ''}" for t in dash.TYPES if n.get(t)) + ".")
        if len(pages) > room:
            txt += f"\nOnly {max(room, 0)} more page(s) fit (at most {dash.MAX_PAGES}): the rest is left out."
        self.l_sum.configure(text=txt)
        self.b_ok.configure(state="normal" if room > 0 else "disabled")

    def build(self, confirm=True):
        pages = self.pages()
        if not pages:
            return False
        d = self.win.d
        replace = self.mode.get() == "replace"
        n_old = sum(len(p["widgets"]) for p in d["pages"])
        if replace and n_old and confirm and messagebox is not None and not messagebox.askyesno(
                "Auto build", f"Replace the whole dashboard ({len(d['pages'])} pages, {n_old} widgets)?",
                parent=self.w):
            return False
        added, left = dash.add_pages(d, pages, replace=replace)
        self.win.sel = None
        msg = f"Auto build: {added} page{'s' if added != 1 else ''} added"
        if left:
            msg += f", {left} left out (at most {dash.MAX_PAGES} pages)"
        self.win._save(msg + " - edit any widget with a double-click")
        self.win.reload()
        self.close()
        return True

    def close(self):
        try:
            self.w.grab_release()
            self.w.destroy()
        except tk.TclError:
            pass


def ask_color(parent, initial, title):
    if colorchooser is None:
        return None
    try:
        _rgb, hx = colorchooser.askcolor(color=initial, parent=parent, title=title)
    except tk.TclError:
        return None
    return dash.norm_color(hx, None) if hx else None


class WidgetDialog:
    """Add / edit one widget: point, type, texts, range, size and every colour, with a live preview."""

    def __init__(self, win, widget, new):
        self.win, self.app, self.new = win, win.app, new
        s = self.app.s
        self.orig = widget
        self.w = w = tk.Toplevel(win.w)
        w.title("mbtool - " + ("Add widget" if new else "Edit widget"))
        help_key(w, "dashboard")
        w.transient(win.w)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.cancel)
        self.fonts = win.fonts
        f = ttk.Frame(w, padding=(12, 10))
        f.pack(fill="both", expand=True)
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nw")
        right = ttk.Frame(f)
        right.grid(row=0, column=1, sticky="n", padx=(16, 0))
        self.v = {k: tk.StringVar() for k in ("source", "point", "type", "title", "unit", "decimals", "min", "max",
                                              "on_at", "on_text", "off_text", "span", "font")}
        self.hints = {}
        r = 0

        def row(label, widget, key, tip=None):
            nonlocal r
            ttk.Label(left, text=label).grid(row=r, column=0, sticky="w", pady=(0, 2))
            widget.grid(row=r, column=1, sticky="we", padx=(8, 0), pady=(0, 2))
            h = ttk.Label(left, text="", style="Hint.TLabel")
            h.grid(row=r, column=2, sticky="w", padx=(6, 0))
            self.hints[key] = h
            if tip:
                Tooltip(widget, tip)
            r += 1
            return widget

        self.cb_src = row("Source", ttk.Combobox(left, textvariable=self.v["source"], width=24, state="readonly",
                                                 postcommand=self._fill_sources), "source",
                          "Main window poll or a device of the Devices window (F11)")
        self.cb_pt = row("Point", ttk.Combobox(left, textvariable=self.v["point"], width=24), "point",
                         "Preset point name, or the register address of a plain poll")
        self.cb_type = row("Type", ttk.Combobox(left, textvariable=self.v["type"], width=24, state="readonly",
                                                values=[dash.TYPE_LABELS[t] for t in dash.TYPES]), "type")
        row("Title", ttk.Entry(left, textvariable=self.v["title"], width=26), "title", "Empty = the point name")
        row("Unit", ttk.Entry(left, textvariable=self.v["unit"], width=10), "unit")
        row("Decimals", ttk.Combobox(left, textvariable=self.v["decimals"], width=8, state="readonly",
                                     values=["Auto"] + [str(i) for i in range(7)]), "decimals")
        self.e_min = row("Min", ttk.Entry(left, textvariable=self.v["min"], width=10), "min",
                         "Gauge / bar: value at the empty end. Empty = automatic")
        self.e_max = row("Max", ttk.Entry(left, textvariable=self.v["max"], width=10), "max",
                         "Gauge / bar: value at the full end. Empty = automatic")
        self.e_on = row("Lamp on at ≥", ttk.Entry(left, textvariable=self.v["on_at"], width=10), "on_at",
                        "Lamp: on when the value is at least this. Empty = on when not 0")
        self.e_ont = row("On text", ttk.Entry(left, textvariable=self.v["on_text"], width=14), "on_text")
        self.e_offt = row("Off text", ttk.Entry(left, textvariable=self.v["off_text"], width=14), "off_text")
        row("Width (columns)", ttk.Spinbox(left, from_=1, to=dash.MAX_COLUMNS, width=4, textvariable=self.v["span"],
                                           state="readonly"), "span")
        row("Text size", ttk.Combobox(left, textvariable=self.v["font"], values=list(dash.FONT_SIZES), width=6,
                                      state="readonly"), "font")
        # colours
        cf = ttk.LabelFrame(right, text="Colours", padding=(8, 4))
        cf.pack(fill="x")
        self.cvar, self.swatch = {}, {}
        for i, k in enumerate(dash.COLOR_KEYS):
            ttk.Label(cf, text=dash.COLOR_LABELS[k]).grid(row=i, column=0, sticky="w")
            sw = tk.Label(cf, width=3, relief="solid", bd=1, cursor="hand2")
            sw.grid(row=i, column=1, padx=6, pady=1)
            sw.bind("<Button-1>", lambda e, k=k: self.pick(k))
            self.swatch[k] = sw
            self.cvar[k] = tk.StringVar()
            e = ttk.Entry(cf, textvariable=self.cvar[k], width=9)
            e.grid(row=i, column=2, pady=1)
            b = ttk.Button(cf, text="...", width=3, command=lambda k=k: self.pick(k))
            b.grid(row=i, column=3, padx=(4, 0))
            Tooltip(b, "Choose a colour")
        tf = ttk.Frame(cf)
        tf.grid(row=len(dash.COLOR_KEYS), column=0, columnspan=4, sticky="we", pady=(6, 0))
        self.themevar = tk.StringVar(value=win.themevar.get())
        ttk.Combobox(tf, textvariable=self.themevar, values=list(dash.THEMES), width=12,
                     state="readonly").pack(side="left")
        ttk.Button(tf, text="Use theme", command=self.use_theme).pack(side="left", padx=(4, 0))
        bfx = ttk.Button(tf, text="Fix contrast", command=self.fix_contrast)
        bfx.pack(side="left", padx=(4, 0))
        Tooltip(bfx, "Make title and value text black or white, whichever reads better on the background")
        self.l_contrast = ttk.Label(cf, text="", style="Hint.TLabel", wraplength=int(300 * s))
        self.l_contrast.grid(row=len(dash.COLOR_KEYS) + 1, column=0, columnspan=4, sticky="w")
        ttk.Label(right, text="Preview").pack(anchor="w", pady=(8, 2))
        self.pv = tk.Canvas(right, width=int(300 * s), height=int(win.pg["tile_h"] * s), highlightthickness=0,
                            bg=win.pg["page"])
        self.pv.pack()
        bf = ttk.Frame(f)
        bf.grid(row=1, column=0, columnspan=2, sticky="e", pady=(10, 0))
        self.b_ok = ttk.Button(bf, text="Add" if new else "Save", command=self.ok)
        self.b_ok.pack(side="left")
        ttk.Button(bf, text="Cancel", command=self.cancel).pack(side="left", padx=(6, 0))
        self.l_err = ttk.Label(f, text="", style="Hint.TLabel")
        self.l_err.grid(row=1, column=0, sticky="w", pady=(10, 0))
        # values
        self.labels = {}
        self.v["source"].set(self.app.source_label(widget["source"]))
        self._fill_points()
        self.v["point"].set(self._label_of(widget["point"]))
        for k in ("title", "unit", "min", "max", "on_at", "on_text", "off_text"):
            self.v[k].set(str(widget[k]))
        self.v["type"].set(dash.TYPE_LABELS[widget["type"]])
        self.v["decimals"].set(str(widget["decimals"]))
        self.v["span"].set(str(widget["span"]))
        self.v["font"].set(widget["font"])
        for k in dash.COLOR_KEYS:
            self.cvar[k].set(widget["colors"][k])
        self.cb_src.bind("<<ComboboxSelected>>", lambda e: (self._fill_points(), self.v["point"].set("")))
        self.cb_pt.bind("<<ComboboxSelected>>", lambda e: self._point_chosen())
        for var in list(self.v.values()) + list(self.cvar.values()):
            var.trace_add("write", lambda *_: self.refresh())
        w.bind("<Escape>", lambda e: self.cancel())
        w.bind("<Return>", lambda e: self.ok())
        self.refresh()
        w.grab_set()
        self.cb_pt.focus_set()

    # ----- points -----
    def _fill_sources(self):
        self.cb_src.configure(values=[self.app.source_label(n) for n in self.app.source_names()])

    def _fill_points(self):
        src = self.app.source_from_label(self.v["source"].get())
        pts = self.app.source_points(src)
        self.labels = {lab: (k, unit) for k, lab, unit in pts}
        self.cb_pt.configure(values=list(self.labels))

    def _label_of(self, key):
        return next((lab for lab, (k, _u) in self.labels.items() if k == key), key)

    def _key(self):
        txt = self.v["point"].get().strip()
        return self.labels.get(txt, (txt, ""))[0]

    def _point_chosen(self):
        key, unit = self.labels.get(self.v["point"].get(), (None, ""))
        if key is not None and unit and not self.v["unit"].get():
            self.v["unit"].set(unit)
        # a preset point's allowed range is a good start for a gauge
        src = self.app.source_from_label(self.v["source"].get())
        lo, hi = self.app.point_range(src, key) if key is not None else (None, None)
        if lo is not None and not self.v["min"].get():
            self.v["min"].set(f"{lo:g}")
        if hi is not None and not self.v["max"].get():
            self.v["max"].set(f"{hi:g}")

    # ----- colours -----
    def pick(self, k):
        c = ask_color(self.w, dash.norm_color(self.cvar[k].get(), "#808080"), dash.COLOR_LABELS[k])
        if c:
            self.cvar[k].set(c)

    def use_theme(self):
        for k, c in dash.theme_colors(self.themevar.get()).items():
            self.cvar[k].set(c)

    def fix_contrast(self):
        bg = dash.norm_color(self.cvar["bg"].get(), None)
        if bg is None:
            return
        for k in ("title", "value"):
            if dash.contrast(bg, dash.norm_color(self.cvar[k].get(), bg)) < 3.0:
                self.cvar[k].set(dash.readable_on(bg) if k == "value" else _mix(dash.readable_on(bg), bg, 0.3))

    # ----- live check + preview -----
    def raw(self):
        tl = {v: k for k, v in dash.TYPE_LABELS.items()}
        d = {k: self.v[k].get() for k in ("title", "unit", "decimals", "min", "max", "on_at", "on_text", "off_text",
                                           "span", "font")}
        d.update(id=self.orig["id"], type=tl.get(self.v["type"].get(), "value"),
                 source=self.app.source_from_label(self.v["source"].get()), point=self._key(),
                 colors={k: self.cvar[k].get() for k in dash.COLOR_KEYS})
        return d

    def refresh(self):
        w, errs = dash.validate_widget(self.raw())
        for k, h in self.hints.items():
            h.configure(text=errs.get(k, ""))
        bad_col = [dash.COLOR_LABELS[k.split(".", 1)[1]] for k in errs if k.startswith("color.")]
        for k in dash.COLOR_KEYS:
            c = dash.norm_color(self.cvar[k].get(), None)
            try:
                self.swatch[k].configure(bg=c or "#ffffff", text="" if c else "?")
            except tk.TclError:
                pass
        t = w["type"]
        for e, on in ((self.e_min, t in ("gauge", "bar")), (self.e_max, t in ("gauge", "bar")),
                      (self.e_on, t == "lamp"), (self.e_ont, t in ("lamp", "value")),
                      (self.e_offt, t in ("lamp", "value"))):
            e.configure(state="normal" if on else "disabled")
        warn = dash.contrast_warnings(w["colors"], t)
        msg = []
        if bad_col:
            msg.append("Not a colour: " + ", ".join(bad_col) + " (use #rrggbb)")
        if warn:
            msg.append("Hard to read: " + ", ".join(f"{dash.COLOR_LABELS[k]} {r:.1f}:1" for k, r in warn)
                       + " (3:1 or more recommended) - try 'Fix contrast'")
        self.l_contrast.configure(text="\n".join(msg))
        self.errs = errs
        self.l_err.configure(text="")
        self.preview(w)

    def preview(self, w):
        cv = self.pv
        cv.delete("all")
        cv.configure(bg=self.win.pg["page"])
        st = dash.tile_state(w, self.app.dash_data, now=time.time())
        if st["status"] == "none":  # nothing read yet: show a made-up value so the colours can be judged
            st.update(text="123.4" if w["type"] != "lamp" else w["on_text"], status="ok", on=True,
                      frac=0.62, lo=0.0, hi=200.0, hist=[(i, 50 + 30 * math.sin(i / 4)) for i in range(40)])
            if w["type"] == "lamp":
                st["text"] = w["on_text"]
        pad = 8
        draw_tile(cv, (pad, pad, int(cv["width"]) - pad, int(cv["height"]) - pad), w, st, self.fonts)

    def ok(self):
        w, errs = dash.validate_widget(self.raw())
        if errs:
            self.l_err.configure(text="Fix: " + ", ".join(errs))
            return False
        self.win.commit(w, self.new)
        self.close()
        return True

    def cancel(self):
        self.close()

    def close(self):
        try:
            self.w.grab_release()
            self.w.destroy()
        except tk.TclError:
            pass
