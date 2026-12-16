"""AI dashboard bridge: the shared files (context, proposals), checking pages an AI wrote, the MCP tools, and the
window asking the owner to Apply or Decline (driven in-process)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "src"))
import os
import tempfile
import threading
import time
import tkinter as tk
import unittest

import aidash as A
import dashboard as D
import monitor as M

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDM = os.path.join(HERE, "presets", "library", "eastron_sdm120.json")


def ctx_with(points=None):
    pts = points or [{"key": "Voltage", "label": "Voltage", "unit": "V", "type": "float32", "min": None, "max": None,
                      "enum": {}, "group": "measure"},
                     {"key": "Pressure", "label": "Pressure", "unit": "bar", "type": "float32", "min": 0, "max": 16,
                      "enum": {}, "group": "measure"},
                     {"key": "Run", "label": "Run", "unit": "", "type": "bool", "min": None, "max": None,
                      "enum": {"0": "Stop", "1": "Run"}, "group": "status"}]
    return {"updated": time.time(), "open": True, "dashboard": D.norm_dashboard(None)[0],
            "sources": [{"source": "Pump 1", "label": "Pump 1", "page_name": "Pump 1", "active": True, "points": pts},
                        {"source": "", "label": "Main window", "page_name": "Main window", "active": False,
                         "points": [{"key": "0", "label": "Address 40001", "unit": "", "type": "", "min": None,
                                     "max": None, "enum": {}, "group": ""}]}]}


class Files(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_context(self):
        self.assertIsNone(A.read_context(self.d))
        self.assertFalse(A.context_fresh(None))
        c = ctx_with()
        A.write_context(self.d, c["sources"], c["dashboard"], now=1000.0)
        got = A.read_context(self.d)
        self.assertTrue(A.context_fresh(got, now=1010.0))
        self.assertFalse(A.context_fresh(got, now=1000.0 + A.CONTEXT_FRESH_S + 1))
        A.close_context(self.d)
        self.assertFalse(A.context_fresh(A.read_context(self.d), now=1001.0))
        self.assertEqual(A.find_source(got, "main window")["source"], "")
        self.assertEqual(A.find_source(got, "PUMP 1")["source"], "Pump 1")
        self.assertIsNone(A.find_source(got, "Pump 2"))
        self.assertEqual(A.bridge_dir(os.path.join(self.d, "s.json")), os.path.join(self.d, A.DIR_NAME))

    def test_proposals(self):
        pid = A.new_proposal(self.d, "add", [D.new_page("X")], "hello", now=5000.0)
        p = A.read_proposal(self.d, pid)
        self.assertEqual((p["status"], p["mode"], p["note"]), ("pending", "add", "hello"))
        self.assertIsNone(A.read_proposal(self.d, "../context"))       # ids are checked: no paths
        self.assertEqual([x["id"] for x in A.pending(self.d, now=5001.0)], [pid])
        self.assertTrue(A.answer(self.d, pid, "approved", "ok"))
        self.assertEqual(A.pending(self.d, now=5002.0), [])
        self.assertEqual(A.wait_answer(self.d, pid, 0)["status"], "approved")
        old = A.new_proposal(self.d, "replace", [], now=6000.0)
        self.assertEqual(A.pending(self.d, now=6000.0 + A.EXPIRE_S + 1), [])
        self.assertEqual(A.read_proposal(self.d, old)["status"], "expired")
        A.pending(self.d, now=5000.0 + A.KEEP_S + 10)                   # answered files go after a day
        self.assertIsNone(A.read_proposal(self.d, pid))
        with self.assertRaises(ValueError):
            A.new_proposal(self.d, "delete", [])

    def test_wait_answer_from_another_thread(self):
        pid = A.new_proposal(self.d, "add", [])
        threading.Timer(0.3, lambda: A.answer(self.d, pid, "declined", "no")).start()
        t0 = time.time()
        p = A.wait_answer(self.d, pid, 5, poll=0.05)
        self.assertEqual(p["status"], "declined")
        self.assertLess(time.time() - t0, 3)


class CheckPages(unittest.TestCase):
    def test_defaults_from_the_point(self):
        pages, errs, _ = A.check_pages([{"name": "Pump", "theme": "Light", "tile_h": "Large", "widgets": [
            {"source": "Pump 1", "point": "Pressure"},
            {"source": "pump 1", "point": "Voltage", "type": "gauge"},
            {"source": "Pump 1", "point": "Run", "title": "Running", "span": 2},
            {"source": "Main window", "point": "Address 40001", "font": "XL"}]}], ctx_with())
        self.assertEqual(errs, [])
        ws = pages[0]["widgets"]
        self.assertEqual((ws[0]["type"], ws[0]["unit"], ws[0]["min"], ws[0]["max"]), ("gauge", "bar", "0", "16"))
        self.assertEqual((ws[1]["type"], ws[1]["min"], ws[1]["max"]), ("gauge", "", ""))  # no range: automatic
        self.assertEqual((ws[2]["type"], ws[2]["on_text"], ws[2]["title"], ws[2]["span"]), ("lamp", "Run", "Running", 2))
        self.assertEqual((ws[3]["source"], ws[3]["point"], ws[3]["font"]), ("", "0", "XL"))
        self.assertEqual((pages[0]["tile_h"], pages[0]["page"]), (200, D.THEMES["Light"]["page"]))
        self.assertEqual(ws[0]["colors"], D.theme_colors("Light"))
        self.assertEqual(pages[0]["columns"], 3)

    def test_errors(self):
        c = ctx_with()
        _p, errs, _ = A.check_pages([], c)
        self.assertTrue(errs)
        _p, errs, _ = A.check_pages([
            {"name": "A", "theme": "Neon", "columns": 12, "widgets": [
                {"source": "Pump 9", "point": "Voltage"},
                {"source": "Pump 1", "point": "Volts"},
                {"source": "Pump 1", "point": "Voltage", "type": "dial"},
                {"source": "Pump 1", "point": "Pressure", "min": 10, "max": 5},
                {"source": "Pump 1", "point": "Voltage", "colors": {"bg": "blue"}}]},
            {"name": "a", "widgets": []}, {"widgets": [{"source": "Pump 1", "point": "Run"}]}], c)
        text = "\n".join(errs)
        for part in ("unknown theme 'Neon'", "columns must be", "unknown source 'Pump 9'", "no point 'Volts'",
                     "unknown type 'dial'", "max must be greater", "color.bg use #rrggbb", "used twice",
                     "at least one widget", "needs a name"):
            self.assertIn(part, text)


class Merge(unittest.TestCase):
    def test_replace_pages(self):
        dash, _ = D.norm_dashboard(None)
        D.add_pages(dash, [D.new_page("Meter"), D.new_page("Pump")])
        dash["pages"][1]["widgets"] = [dict(D.new_widget(point="x"), id="w7")]
        new = D.new_page("pump")
        new["widgets"] = [D.new_widget(point="y"), D.new_widget(point="z")]
        self.assertEqual(D.merge_pages(dash, [new, D.new_page("Tank")], "replace_pages"), (2, 0))
        self.assertEqual([p["name"] for p in dash["pages"]], ["Meter", "Pump", "Tank"])  # name and place kept
        self.assertEqual([w["point"] for w in dash["pages"][1]["widgets"]], ["y", "z"])
        self.assertEqual(dash["active"], 1)
        self.assertEqual(len(D.all_ids(dash)), 2)
        self.assertEqual(D.norm_dashboard(dash)[1], [])
        self.assertEqual(D.merge_pages(dash, [D.new_page("Only")], "replace"), (1, 0))
        self.assertEqual([p["name"] for p in dash["pages"]], ["Only"])


class Tools(unittest.TestCase):
    """The MCP tool functions, called directly."""

    @classmethod
    def setUpClass(cls):
        import mbtool_mcp
        cls.T = mbtool_mcp

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.T._DASH["dir"] = self.d

    def tearDown(self):
        self.T._DASH["dir"] = None

    def test_needs_the_window(self):
        for res in (self.T.dashboard_context(), self.T.dashboard_auto_build(wait_s=0),
                    self.T.dashboard_propose([{"name": "x", "widgets": []}], wait_s=0)):
            self.assertFalse(res["ok"])
            self.assertIn("not running", res["error"])
        self.assertFalse(self.T.dashboard_proposal_status("123")["ok"])

    def test_context_propose_auto_build(self):
        c = ctx_with()
        A.write_context(self.d, c["sources"], c["dashboard"])
        res = self.T.dashboard_context()
        self.assertTrue(res["ok"])
        self.assertEqual([s["label"] for s in res["sources"]], ["Pump 1", "Main window"])
        self.assertIn("replace_pages", res["modes"])
        bad = self.T.dashboard_propose([{"name": "P", "widgets": [{"source": "Pump 1", "point": "Nope"}]}], wait_s=0)
        self.assertFalse(bad["ok"])
        self.assertTrue(any("no point 'Nope'" in e for e in bad["errors"]))
        self.assertEqual(A.pending(self.d), [])                       # nothing reached the owner
        self.assertFalse(self.T.dashboard_propose([{"name": "P"}], mode="merge", wait_s=0)["ok"])
        ok = self.T.dashboard_propose([{"name": "P", "widgets": [{"source": "Pump 1", "point": "Pressure"}]}],
                                      note="first try", wait_s=0)
        self.assertEqual((ok["ok"], ok["status"]), (True, "pending"))
        self.assertIn("dashboard_proposal_status", ok["next"])
        self.assertIn("P (1: 1 gauge)", ok["proposed"])
        threading.Timer(0.2, lambda: A.answer(self.d, ok["proposal_id"], "approved", "applied")).start()
        st = self.T.dashboard_proposal_status(ok["proposal_id"], wait_s=5)
        self.assertEqual((st["status"], st["detail"]), ("approved", "applied"))
        auto = self.T.dashboard_auto_build(wait_s=0)                  # default: the active sources only
        p = A.read_proposal(self.d, auto["proposal_id"])
        self.assertEqual([pg["name"] for pg in p["pages"]], ["Pump 1"])
        self.assertEqual(p["pages"][0]["widgets"][0]["type"], "lamp")
        self.assertFalse(self.T.dashboard_auto_build(sources=["Pump 7"], wait_s=0)["ok"])
        self.assertFalse(self.T.dashboard_auto_build(theme="Neon", wait_s=0)["ok"])


class Gui(unittest.TestCase):
    """The window publishes its context and asks the owner about proposals."""

    @classmethod
    def setUpClass(cls):
        import mbtool as MB
        import mbtool_mcp
        cls.MB, cls.T = MB, mbtool_mcp
        cls.dir = tempfile.mkdtemp()
        cls.saved = (MB.SETTINGS_FILE, MB.HOME_SETTINGS)
        MB.SETTINGS_FILE = os.path.join(cls.dir, "settings.json")
        MB.HOME_SETTINGS = os.path.join(cls.dir, "home_settings.json")
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.app = MB.MasterApp(cls.root)
        cls.app.devices = [M.norm_device({"name": "SDM", "conn": {"mode": "TCP", "host": "127.0.0.1", "port": "1"},
                                          "unit": "2", "preset": SDM})]
        mbtool_mcp._DASH["dir"] = cls.app.ai_dash.dir

    @classmethod
    def tearDownClass(cls):
        cls.T._DASH["dir"] = None
        try:
            if cls.app.dash_win and cls.app.dash_win.alive():
                cls.app.dash_win.close()
            cls.root.destroy()
        finally:
            cls.MB.SETTINGS_FILE, cls.MB.HOME_SETTINGS = cls.saved

    def test_1_flow(self):
        app, T = self.app, self.T
        self.assertEqual(app.ai_dash.dir, os.path.join(self.dir, A.DIR_NAME))
        app.ai_dash.last_ctx = 0
        app.ai_dash.tick()
        ctx = T.dashboard_context()
        self.assertTrue(ctx["ok"])
        sdm = next(s for s in ctx["sources"] if s["label"] == "SDM")
        self.assertIn("Voltage", [p["key"] for p in sdm["points"]])
        # a proposal opens the Apply / Decline window; Apply changes the dashboard and tells the AI
        res = T.dashboard_propose([{"name": "Energy", "widgets": [{"source": "SDM", "point": "Voltage"},
                                                                  {"source": "SDM", "point": "Frequency",
                                                                   "type": "spark"}]}],
                                  note="two values", wait_s=0)
        self.assertEqual(res["status"], "pending")
        app.ai_dash.tick()
        dlg = app.ai_dash.dialog
        self.assertIsNotNone(dlg)
        self.assertEqual(len(dlg.tree.get_children(dlg.tree.get_children()[0])), 2)
        app.ai_dash.tick()                       # one window at a time, never twice for the same proposal
        self.assertIs(app.ai_dash.dialog, dlg)
        dlg.apply()
        self.assertFalse(dlg.alive())
        pages = app.cfg["dashboard"]["pages"]
        self.assertEqual([p["name"] for p in pages], ["Energy"])     # the empty first page was replaced
        self.assertEqual([w["type"] for w in pages[0]["widgets"]], ["value", "spark"])
        self.assertTrue(app.dash_win and app.dash_win.alive())
        self.assertEqual(T.dashboard_proposal_status(res["proposal_id"])["status"], "approved")
        # Decline (or closing the window) leaves the dashboard alone
        res2 = T.dashboard_auto_build(sources=["SDM"], mode="replace", wait_s=0)
        app.ai_dash.tick()
        self.assertIn("removed", " ".join(str(c.cget("text")) for c in app.ai_dash.dialog.w.winfo_children()[0]
                                          .winfo_children() if isinstance(c, tk.ttk.Label)))
        app.ai_dash.dialog.decline()
        self.assertEqual([p["name"] for p in app.cfg["dashboard"]["pages"]], ["Energy"])
        self.assertEqual(T.dashboard_proposal_status(res2["proposal_id"])["status"], "declined")
        # 'apply further add proposals without asking' - replacing is still asked
        res3 = T.dashboard_auto_build(sources=["SDM"], wait_s=0)
        app.ai_dash.tick()
        app.ai_dash.dialog.auto.set(True)
        app.ai_dash.dialog.apply()
        self.assertEqual([p["name"] for p in app.cfg["dashboard"]["pages"]], ["Energy", "SDM"])
        res4 = T.dashboard_propose([{"name": "More", "widgets": [{"source": "SDM", "point": "Current"}]}], wait_s=0)
        app.ai_dash.tick()
        self.assertIsNone(app.ai_dash.dialog)
        self.assertEqual(T.dashboard_proposal_status(res4["proposal_id"])["status"], "approved")
        res5 = T.dashboard_propose([{"name": "energy", "widgets": [{"source": "SDM", "point": "Current"}]}],
                                   mode="replace_pages", wait_s=0)
        app.ai_dash.tick()
        self.assertIsNotNone(app.ai_dash.dialog)
        app.ai_dash.dialog.apply()
        pages = app.cfg["dashboard"]["pages"]
        self.assertEqual([p["name"] for p in pages], ["Energy", "SDM", "More"])
        self.assertEqual([w["point"] for w in pages[0]["widgets"]], ["Current"])
        self.assertEqual(T.dashboard_proposal_status(res5["proposal_id"])["status"], "approved")
        self.assertEqual(T.dashboard_proposal_status(res3["proposal_id"])["status"], "approved")

    def test_2_closed_window(self):
        self.app.ai_dash.close()
        res = self.T.dashboard_context()
        self.assertFalse(res["ok"])
        self.assertIn("not running", res["error"])


if __name__ == "__main__":
    unittest.main()
