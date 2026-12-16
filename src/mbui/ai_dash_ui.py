"""The window's side of the AI dashboard bridge (src/aidash.py): it publishes what the Dashboard can show, and asks
the owner to Apply or Decline every dashboard change an AI client proposes over MCP."""
from .common import *  # noqa: F401,F403 - shared imports, settings, constants and helpers
from . import common as _common
import aidash
import dashboard as dash

CONTEXT_EVERY_S = 3.0
ENUM_KEEP = 8


class AiDashBridge:
    """Called from MasterApp._monitor_tick (Tk thread, every 0.5 s)."""

    def __init__(self, app):
        self.app = app
        self.last_ctx = 0.0
        self.dialog = None
        self.auto_add = False     # owner ticked 'apply further "add" proposals without asking' (until mbtool closes)
        self.handled = set()

    @property
    def dir(self):
        return aidash.bridge_dir(_common.SETTINGS_FILE)

    def sources(self):
        app, out = self.app, []
        for src in app.source_names():
            pts = app.source_point_info(src)
            if not pts:
                continue
            for p in pts:
                if p.get("enum"):
                    p["enum"] = dict(list(p["enum"].items())[:ENUM_KEEP])
            out.append({"source": src, "label": app.source_label(src), "page_name": app.source_page_name(src),
                        "active": src != "" or bool(app.preset) or app.state != "off", "points": pts})
        return out

    def tick(self, now=None):
        now = time.time() if now is None else now
        if now - self.last_ctx >= CONTEXT_EVERY_S:
            self.last_ctx = now
            aidash.write_context(self.dir, self.sources(), self.app.cfg["dashboard"], now)
        if self.dialog is not None and self.dialog.alive():
            return
        self.dialog = None
        for p in aidash.pending(self.dir, now):
            if p["id"] in self.handled:
                continue
            self.handled.add(p["id"])
            if self.auto_add and p["mode"] == "add":
                self.apply(p)
            else:
                self.dialog = ProposalDialog(self, p)
            break

    def apply(self, p):
        """Put a proposal into the dashboard; returns the message also written back to the AI."""
        app = self.app
        d = json.loads(json.dumps(app.cfg["dashboard"]))
        n, left = dash.merge_pages(d, p["pages"], p["mode"])
        app.set_dashboard(d)
        win = app.open_dashboard()
        win.reload()
        msg = f"applied: {n} page{'s' if n != 1 else ''} " + ("added" if p["mode"] == "add" else "changed or added")
        if left:
            msg += f", {left} left out (at most {dash.MAX_PAGES} pages)"
        win.l_msg.configure(text=f"AI dashboard proposal {msg}")
        aidash.answer(self.dir, p["id"], "approved", msg)
        return msg

    def decline(self, p, why="declined by the owner"):
        aidash.answer(self.dir, p["id"], "declined", why)

    def close(self):
        if self.dialog is not None and self.dialog.alive():
            self.dialog.close()
        try:
            aidash.close_context(self.dir)
        except OSError:
            pass


class ProposalDialog:
    """'An AI asks to change the dashboard': what, how (add / replace), every widget; Apply or Decline."""

    def __init__(self, bridge, p):
        self.bridge, self.p, app = bridge, p, bridge.app
        s = app.s
        self.w = w = tk.Toplevel(app.root)
        w.title("mbtool - AI dashboard proposal")
        help_key(w, "ai-dashboard")
        w.protocol("WM_DELETE_WINDOW", self.decline)
        f = ttk.Frame(w, padding=(12, 10))
        f.pack(fill="both", expand=True)
        n = sum(len(pg["widgets"]) for pg in p["pages"])
        ttk.Label(f, text="An AI client asks to change the dashboard", style="Conn.TLabel").pack(anchor="w")
        mode = aidash.MODE_TEXT.get(p["mode"], p["mode"])
        ttk.Label(f, wraplength=int(520 * s), justify="left",
                  text=f"{len(p['pages'])} page{'s' if len(p['pages']) != 1 else ''} with {n} widgets, {mode}. "
                       "Only the dashboard changes: nothing is written to any device.").pack(anchor="w", pady=(4, 0))
        if p["mode"] == "replace":
            ttk.Label(f, style="SBad.TLabel", text="Your current pages will be removed.").pack(anchor="w")
        if p.get("note"):
            ttk.Label(f, wraplength=int(520 * s), justify="left", style="Info.TLabel",
                      text="Note from the AI (its own words): " + p["note"]).pack(anchor="w", pady=(4, 0))
        tf = ttk.Frame(f)
        tf.pack(fill="both", expand=True, pady=(8, 0))
        self.tree = tv = ttk.Treeview(tf, columns=("type", "source", "point"), height=12)
        for col, text, wd in (("#0", "Page / widget", 220), ("type", "Type", 90), ("source", "Source", 120),
                              ("point", "Point", 160)):
            tv.heading(col, text=text, anchor="w")
            tv.column(col, width=int(wd * s), anchor="w")
        sb = ttk.Scrollbar(tf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        for pg in p["pages"]:
            node = tv.insert("", "end", text=f"{pg['name']}  ({len(pg['widgets'])})", open=len(p["pages"]) <= 2)
            for wd in pg["widgets"]:
                tv.insert(node, "end", text=wd["title"] or wd["point"],
                          values=(dash.TYPE_LABELS.get(wd["type"], wd["type"]), app.source_label(wd["source"]),
                                  wd["point"]))
        self.auto = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(f, variable=self.auto,
                             text="Apply further 'add new pages' proposals without asking, until mbtool closes")
        cb.pack(anchor="w", pady=(8, 0))
        Tooltip(cb, "Handy while an AI builds pages step by step.\nReplacing pages is always asked.")
        bf = ttk.Frame(f)
        bf.pack(anchor="e", pady=(10, 0))
        self.b_ok = ttk.Button(bf, text="Apply", command=self.apply)
        self.b_ok.pack(side="left")
        ttk.Button(bf, text="Decline", command=self.decline).pack(side="left", padx=(6, 0))
        w.bind("<Escape>", lambda e: self.decline())
        self.job = None
        try:
            w.lift()
            w.attributes("-topmost", True)  # the owner is probably looking at the AI chat, not at mbtool
            self.job = w.after(1500, self._not_topmost)
        except tk.TclError:
            pass

    def _not_topmost(self):
        self.job = None
        if self.alive():
            self.w.attributes("-topmost", False)

    def alive(self):
        try:
            return bool(self.w.winfo_exists())
        except tk.TclError:
            return False

    def apply(self):
        if self.auto.get():
            self.bridge.auto_add = True
        self.close()
        self.bridge.apply(self.p)

    def decline(self):
        self.close()
        self.bridge.decline(self.p)

    def close(self):
        try:
            if self.job:
                self.w.after_cancel(self.job)
                self.job = None
            self.w.destroy()
        except tk.TclError:
            pass
