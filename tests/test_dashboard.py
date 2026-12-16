"""Dashboard (Tools > Dashboard, Ctrl+D): the pure helpers in dashboard.py (widget checks, colours and contrast,
layout, live values, tile state) and the window driven in-process (add / edit / colours / order / remove, values from
MasterApp.feed, alarm marking, settings and workspace round trip, clean close)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "src"))
import json
import os
import tempfile
import time
import tkinter as tk
import unittest

import dashboard as D
import monitor as M


class Pure(unittest.TestCase):
    def test_colors(self):
        self.assertEqual(D.norm_color("#ABC", None), "#aabbcc")
        self.assertEqual(D.norm_color(" #12aB9f ", None), "#12ab9f")
        for bad in ("red", "#12345", "#1234567", 5, None, "#ggg000"):
            self.assertIsNone(D.norm_color(bad, None), bad)
        self.assertAlmostEqual(D.contrast("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(D.contrast("#777777", "#777777"), 1.0)
        self.assertEqual(D.readable_on("#ffffff"), "#111111")
        self.assertEqual(D.readable_on("#101010"), "#ffffff")
        for name, t in D.THEMES.items():  # every built-in theme is readable
            self.assertEqual(D.contrast_warnings(D.theme_colors(name), "value"), [], name)
        c = D.theme_colors("Light")
        c["value"] = "#fafafa"
        self.assertEqual([k for k, _r in D.contrast_warnings(c, "value")], ["value"])

    def test_validate_widget(self):
        w, e = D.validate_widget({"type": "gauge", "point": "Voltage", "min": "0", "max": "250,5", "decimals": "1",
                                  "span": "2", "colors": {"bg": "#FFF", "accent": "#00ff00"}})
        self.assertEqual(e, {})
        self.assertEqual((w["min"], w["max"], w["decimals"], w["span"]), ("0", "250.5", 1, 2))
        self.assertEqual(w["colors"]["bg"], "#ffffff")
        self.assertEqual(w["colors"]["title"], D.THEMES[D.DEFAULT_THEME]["title"])  # missing -> theme
        _w, e = D.validate_widget({"type": "dial", "point": "", "min": "x", "max": "nan", "decimals": 9, "span": 0,
                                   "colors": {"bg": "blue"}})
        self.assertEqual(set(e), {"type", "point", "min", "max", "decimals", "span", "color.bg"})
        _w, e = D.validate_widget({"point": "a", "min": 10, "max": 10})
        self.assertIn("max", e)
        self.assertEqual(D.validate_widget("x"), (None, {"widget": "not an object"}))

    def test_norm_dashboard(self):
        d, warn = D.norm_dashboard(None)
        self.assertEqual((len(d["pages"]), d["pages"][0]["columns"], d["pages"][0]["widgets"], warn), (1, 3, [], []))
        raw = {"columns": 99, "tile_h": 5, "page": "#000", "widgets": [
            {"point": "a", "id": "w1"}, {"point": "b", "id": "w1"}, {"point": ""}, "junk",
            {"point": "c", "colors": {"value": "pink"}}]}
        d, warn = D.norm_dashboard(raw)  # the single-page form of 1.5.0 becomes page 1
        self.assertEqual(len(d["pages"]), 1)
        full, d = d, d["pages"][0]
        self.assertEqual(d["columns"], 3)
        self.assertEqual(d["tile_h"], 80)
        self.assertEqual(d["page"], "#000000")
        self.assertEqual([w["point"] for w in d["widgets"]], ["a", "b", "c"])
        self.assertEqual(len({w["id"] for w in d["widgets"]}), 3)  # duplicate ids renumbered
        self.assertEqual(len(warn), 3)  # empty point, junk, bad colour
        self.assertEqual(D.norm_dashboard(json.loads(json.dumps(full)))[0], full)  # stable

    def test_pages(self):
        raw = {"pages": [{"name": "Meters", "widgets": [{"point": "a", "id": "w1"}]},
                         {"name": "meters", "columns": 6, "widgets": [{"point": "b", "id": "w1"}]},
                         "junk", {"widgets": [{"point": "c"}]}],
               "active": 9, "rotate_s": 7}
        d, warn = D.norm_dashboard(raw)
        self.assertEqual([p["name"] for p in d["pages"]], ["Meters", "meters (2)", "Page 4"])
        self.assertEqual(len(D.all_ids(d)), 3)  # ids unique across pages
        self.assertEqual((d["active"], d["rotate_s"], d["pages"][1]["columns"]), (0, 0, 6))
        self.assertEqual(len(warn), 1)  # the junk page
        d2, _w = D.norm_dashboard({"pages": [{"name": f"p{i}"} for i in range(30)], "rotate_s": 10, "active": 3})
        self.assertEqual((len(d2["pages"]), d2["rotate_s"], d2["active"]), (D.MAX_PAGES, 10, 3))
        self.assertEqual(D.norm_dashboard({"pages": []})[0]["pages"][0]["name"], "Page 1")
        wid = d["pages"][0]["widgets"][0]["id"]
        self.assertTrue(D.move_to_page(d, wid, 2))
        self.assertEqual(D.find_widget(d, wid)[0], 2)
        self.assertFalse(D.move_to_page(d, wid, 2))  # same page
        self.assertFalse(D.move_to_page(d, wid, 7))  # no such page
        self.assertFalse(D.move_to_page(d, "nope", 0))
        pg = D.apply_theme(d["pages"][2], "Light")
        self.assertEqual(pg["page"], D.THEMES["Light"]["page"])
        self.assertTrue(all(w["colors"] == D.theme_colors("Light") for w in pg["widgets"]))
        self.assertEqual(D.unique_name("A", {"a", "a (2)"}), "A (3)")

    def test_layout(self):
        ws = [{"id": "a", "span": 1}, {"id": "b", "span": 2}, {"id": "c", "span": 2}, {"id": "d", "span": 9}]
        rects, total = D.layout(ws, 3, 340, 100, gap=10, pad=10)
        r = {wid: (x0, y0, x1, y1) for wid, x0, y0, x1, y1 in rects}
        self.assertEqual(r["a"], (10, 10, 110, 110))
        self.assertEqual(r["b"], (120, 10, 330, 110))
        self.assertEqual(r["c"][:2], (10, 120))  # does not fit in row 1 -> next row
        self.assertEqual(r["d"], (10, 230, 330, 330))  # span limited to the column count
        self.assertEqual(total, 340)
        self.assertEqual(D.hit(rects, 200, 50), "b")
        self.assertIsNone(D.hit(rects, 115, 50))
        self.assertEqual(D.layout([], 3, 300, 100)[1], 20)

    def test_data_and_tile_state(self):
        clock = [1000.0]
        data = D.DashData(keep=5, clock=lambda: clock[0])
        g, _e = D.validate_widget({"type": "gauge", "source": "Meter", "point": "V", "min": "0", "max": "200",
                                   "unit": "V"})
        st = D.tile_state(g, data)
        self.assertEqual((st["status"], st["text"], st["title"]), ("none", "--", "V"))
        for i in range(8):
            data.feed("Meter", 990 + i, {"V": 100.0 + i, "On": True, "Name": "abc"})
        self.assertEqual(len(data.history("Meter", "V")), 5)
        st = D.tile_state(g, data)
        self.assertEqual((st["status"], st["text"], st["unit"]), ("ok", "107", "V"))
        self.assertAlmostEqual(st["frac"], 107 / 200)
        clock[0] = 1020.0
        self.assertEqual(D.tile_state(g, data)["status"], "stale")
        data.feed("Meter", 1021, {}, ok=False)
        self.assertEqual(D.tile_state(g, data)["status"], "error")
        lamp, _e = D.validate_widget({"type": "lamp", "source": "Meter", "point": "V", "on_at": "106",
                                      "on_text": "HIGH", "off_text": "low"})
        st = D.tile_state(lamp, data, alarm=True)
        self.assertEqual((st["on"], st["text"], st["alarm"]), (True, "HIGH", True))
        lamp["on_at"] = "500"
        self.assertEqual(D.tile_state(lamp, data)["text"], "low")
        b, _e = D.validate_widget({"source": "Meter", "point": "On"})
        self.assertEqual(D.tile_state(b, data)["text"], "ON")
        t, _e = D.validate_widget({"source": "Meter", "point": "Name"})
        self.assertEqual(D.tile_state(t, data)["text"], "abc")
        sp, _e = D.validate_widget({"type": "spark", "source": "Meter", "point": "V"})
        self.assertEqual(len(D.tile_state(sp, data)["hist"]), 5)
        pts = D.spark_points(data.history("Meter", "V"), 0, 0, 100, 50)
        self.assertEqual((pts[0], pts[1], pts[-2], pts[-1]), (0, 50, 100, 0))
        data.forget("Meter")
        self.assertIsNone(data.value("Meter", "V"))

    def test_format_and_range(self):
        self.assertEqual(D.fmt_number(5.0), "5")
        self.assertEqual(D.fmt_number(3.14159), "3.14")
        self.assertEqual(D.fmt_number(0.012345), "0.012")
        self.assertEqual(D.fmt_number(1234.56), "1234.6")
        self.assertEqual(D.fmt_number(2.5, 0), "2")
        self.assertEqual(D.fmt_number(31.7), "31.7")
        self.assertEqual(D.fmt_number(31.7, 2), "31.70")
        w, _e = D.validate_widget({"point": "x"})
        self.assertEqual(D.gauge_range(w, []), (0.0, 100.0))
        self.assertEqual(D.gauge_range(w, [(0, 50.0), (1, -10.0)]), (-10.0, 60.0))

    def test_alarm_marks(self):
        class R:
            def __init__(self, device, point):
                self.device, self.point = device, point
        marks = D.alarm_points([R("", "40001"), R("Pump", "*")])
        w = {"source": "", "point": "40001"}
        self.assertTrue(D.in_alarm(w, marks))
        self.assertTrue(D.in_alarm({"source": "Pump", "point": "Speed"}, marks))
        self.assertFalse(D.in_alarm({"source": "Meter", "point": "40001"}, marks))

    def test_suggest_widget(self):
        pt = lambda **k: dict({"key": "p", "label": "p", "unit": "", "type": "uint16", "min": None, "max": None,
                               "enum": {}, "group": "measure"}, **k)
        self.assertEqual(D.suggest_widget(pt(type="bool"))["type"], "lamp")
        w = D.suggest_widget(pt(enum={"0": "Stopped", "1": "Running"}, unit="x"))
        self.assertEqual((w["type"], w["on_text"], w["off_text"], w["unit"]), ("lamp", "Running", "Stopped", ""))
        self.assertEqual(D.suggest_widget(pt(enum={"0": "a", "1": "b", "2": "c"}))["type"], "value")
        w = D.suggest_widget(pt(unit="%"))
        self.assertEqual((w["type"], w["min"], w["max"]), ("bar", "0", "100"))
        w = D.suggest_widget(pt(unit="%RH", min=10, max=90))
        self.assertEqual((w["type"], w["min"], w["max"]), ("bar", "10", "90"))
        w = D.suggest_widget(pt(unit="bar", min=0, max=16.5))
        self.assertEqual((w["type"], w["min"], w["max"]), ("gauge", "0", "16.5"))
        self.assertEqual(D.suggest_widget(pt(unit="kWh", min=0, max=1e9))["type"], "value")  # counters stay numbers
        self.assertEqual(D.suggest_widget(pt(unit="V", min=5, max=5))["type"], "value")      # no usable range
        self.assertEqual(D.suggest_widget(pt(unit="V"))["type"], "value")
        # a plain register keeps its label as the title; a preset point shows its own name
        self.assertEqual(D.suggest_widget(pt(key="3", label="Address 40004", type=""))["title"], "Address 40004")
        self.assertEqual(D.suggest_widget(pt(key="Voltage", label="Voltage"))["title"], "")
        for w in (D.suggest_widget(pt(type="bool")), D.suggest_widget(pt(unit="%"))):
            self.assertEqual(D.validate_widget(w)[1], {})

    def test_auto_pages(self):
        pts = ([{"key": f"v{i}", "label": f"v{i}", "unit": "V", "group": "measure"} for i in range(30)]
               + [{"key": "run", "label": "run", "type": "bool", "group": "status"},
                  {"key": "baud", "label": "baud", "unit": "", "group": "comm"},
                  {"key": "kwh", "label": "kwh", "unit": "kWh", "group": "energy"}])
        pages = D.auto_pages([{"source": "M1", "name": "Meter 1", "points": pts}], "Light")
        self.assertEqual([p["name"] for p in pages], ["Meter 1", "Meter 1 (2)"])
        self.assertEqual([len(p["widgets"]) for p in pages], [24, 8])   # comm left out: 30 + run + kwh
        first = pages[0]["widgets"]
        self.assertEqual((first[0]["point"], first[0]["type"]), ("run", "lamp"))  # lamps first
        self.assertEqual(pages[-1]["widgets"][-1]["point"], "kwh")                # counters after measurements
        self.assertTrue(all(w["source"] == "M1" for p in pages for w in p["widgets"]))
        self.assertEqual(pages[0]["widgets"][1]["colors"], D.theme_colors("Light"))
        self.assertEqual((pages[0]["columns"], pages[0]["page"]), (4, D.THEMES["Light"]["page"]))
        with_settings = D.auto_pages([{"source": "M1", "name": "Meter 1", "points": pts}], settings=True, per_page=64)
        self.assertEqual(len(with_settings[0]["widgets"]), 33)
        self.assertEqual(D.count_types(with_settings), {"lamp": 1, "value": 32})
        self.assertEqual(D.auto_pages([{"source": "", "name": "", "points": []}]), [])
        self.assertEqual(D.auto_columns(2), 2)

    def test_add_pages(self):
        new = D.auto_pages([{"source": "A", "name": "Page 1", "points": [{"key": "x", "label": "x"}]},
                            {"source": "B", "name": "B", "points": [{"key": "y", "label": "y"}]}])
        dash, _ = D.norm_dashboard(None)          # one empty page counts as empty: replaced
        self.assertEqual(D.add_pages(dash, new), (2, 0))
        self.assertEqual([p["name"] for p in dash["pages"]], ["Page 1", "B"])
        self.assertEqual(dash["active"], 0)
        self.assertEqual(D.add_pages(dash, new), (2, 0))      # added again: unique names and ids
        self.assertEqual([p["name"] for p in dash["pages"]], ["Page 1", "B", "Page 1 (2)", "B (2)"])
        self.assertEqual(len(D.all_ids(dash)), 4)
        self.assertEqual(dash["active"], 2)
        self.assertEqual(new[0]["widgets"][0]["id"], "")      # the input pages are not changed
        self.assertEqual(D.add_pages(dash, new, replace=True), (2, 0))
        self.assertEqual(len(dash["pages"]), 2)
        many = [D.new_page(f"P{i}") for i in range(D.MAX_PAGES + 3)]
        self.assertEqual(D.add_pages(dash, many), (D.MAX_PAGES - 2, 5))
        self.assertEqual(len(dash["pages"]), D.MAX_PAGES)
        self.assertEqual(D.norm_dashboard(dash)[1], [])

    def test_workspace(self):
        ws, warn = M.normalize_workspace({"version": 1}, ".")
        self.assertIsNone(ws["dashboard"])  # older file: the current dashboard stays
        ws, warn = M.normalize_workspace({"version": 1, "dashboard": {"columns": 4, "widgets": [{"point": "a"}]},
                                          "windows": {"dashboard": {"open": True, "geometry": "800x500+10+10"}}}, ".")
        self.assertEqual(ws["dashboard"]["pages"][0]["columns"], 4)
        self.assertEqual(ws["windows"]["dashboard"]["open"], True)


class Gui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mbtool as MB
        cls.MB = MB
        cls.dir = tempfile.mkdtemp()
        cls.saved = (MB.SETTINGS_FILE, MB.HOME_SETTINGS)
        MB.SETTINGS_FILE = os.path.join(cls.dir, "settings.json")  # never touch the user's settings
        MB.HOME_SETTINGS = os.path.join(cls.dir, "home_settings.json")
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.app = app = MB.MasterApp(cls.root)
        app.devices = [M.norm_device({"name": "Meter", "conn": {"mode": "TCP", "host": "127.0.0.1", "port": "1"},
                                      "unit": "1", "fc": "3", "addr": "0", "qty": "4"})]

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.app.dash_win and cls.app.dash_win.alive():
                cls.app.dash_win.close()
            cls.root.destroy()
        finally:
            cls.MB.SETTINGS_FILE, cls.MB.HOME_SETTINGS = cls.saved

    def pump(self, sec=0.05):
        end = time.time() + sec
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def texts(self, cv):
        return [cv.itemcget(i, "text") for i in cv.find_all() if cv.type(i) == "text"]

    def test_1_add_edit_colours(self):
        app = self.app
        win = app.open_dashboard()
        self.assertIs(app.open_dashboard(), win)
        self.pump()
        self.assertTrue(any("No widgets yet" in t for t in self.texts(win.cv)))
        dlg = win.add()
        dlg.v["source"].set("Meter")
        dlg._fill_points()
        self.assertIn("Address 1", dlg.cb_pt.cget("values"))
        dlg.v["point"].set("")
        self.assertFalse(dlg.ok())  # no point yet
        self.assertTrue(dlg.w.winfo_exists())
        dlg.v["point"].set("Address 1")
        dlg.v["type"].set(D.TYPE_LABELS["gauge"])
        dlg.v["min"].set("0")
        dlg.v["max"].set("500")
        dlg.v["title"].set("Pressure")
        dlg.cvar["bg"].set("#ffffff")
        dlg.cvar["value"].set("#fefefe")
        self.assertIn("Hard to read", dlg.l_contrast.cget("text"))
        dlg.fix_contrast()
        self.assertEqual(dlg.cvar["value"].get(), "#111111")
        self.assertEqual(dlg.l_contrast.cget("text"), "")
        dlg.cvar["accent"].set("oops")
        self.assertIn("Not a colour", dlg.l_contrast.cget("text"))
        self.assertFalse(dlg.ok())
        dlg.cvar["accent"].set("#ff8800")
        self.assertTrue(dlg.ok())
        w = app.cfg["dashboard"]["pages"][0]["widgets"][0]
        self.assertEqual((w["source"], w["point"], w["type"], w["title"]), ("Meter", "1", "gauge", "Pressure"))
        self.assertEqual((w["colors"]["bg"], w["colors"]["accent"]), ("#ffffff", "#ff8800"))
        saved = json.load(open(self.MB.SETTINGS_FILE, encoding="utf-8"))
        self.assertEqual(saved["dashboard"]["pages"][0]["widgets"][0]["colors"]["accent"], "#ff8800")
        # values arrive through the app's normal feed (no polling of its own)
        app.feed("Meter", time.time(), {"0": 7, "1": 250}, ok=True)
        win.draw()
        self.assertIn("250", self.texts(win.cv))
        self.assertIn("ff8800", " ".join(win.cv.itemcget(i, "outline") for i in win.cv.find_all()
                                         if win.cv.type(i) == "arc"))
        # an alarm on that point marks the tile
        rule, errs = M.validate_rule({"device": "Meter", "point": "1", "when": "above", "value": 100})
        self.assertEqual(errs, {})
        app.alarms.set_rules([rule])
        app.feed("Meter", time.time(), {"0": 7, "1": 260}, ok=True)
        app.alarms.tick(time.time() + 5)
        win.draw()
        self.assertIn("ALARM", self.texts(win.cv))
        app.alarms.set_rules([])
        # edit keeps the id, page colour and theme
        win.sel = w["id"]
        dlg = win.edit()
        dlg.v["type"].set(D.TYPE_LABELS["lamp"])
        dlg.v["on_text"].set("RUN")
        dlg.use_theme()
        self.assertTrue(dlg.ok())
        w2 = app.cfg["dashboard"]["pages"][0]["widgets"][0]
        self.assertEqual((w2["id"], w2["type"]), (w["id"], "lamp"))
        self.assertEqual(w2["colors"], D.theme_colors(win.themevar.get()))
        win.draw()
        self.assertIn("RUN", self.texts(win.cv))

    def test_2_order_theme_workspace(self):
        app = self.app
        win = app.open_dashboard()
        first = app.cfg["dashboard"]["pages"][0]["widgets"][0]["id"]
        win.sel = first
        win.duplicate()
        ids = [x["id"] for x in app.cfg["dashboard"]["pages"][0]["widgets"]]
        self.assertEqual(len(ids), 2)
        win.move(-1)
        self.assertEqual([x["id"] for x in app.cfg["dashboard"]["pages"][0]["widgets"]], ids[::-1])
        win.colvar.set("2")
        win.hvar.set("Large")
        win._layout_changed()
        pg = app.cfg["dashboard"]["pages"][0]
        self.assertEqual((pg["columns"], pg["tile_h"]), (2, 200))
        win.themevar.set("Control room")
        win.apply_theme()
        self.assertEqual(app.cfg["dashboard"]["pages"][0]["page"], D.THEMES["Control room"]["page"])
        self.assertTrue(all(x["colors"] == D.theme_colors("Control room") for x in app.cfg["dashboard"]["pages"][0]["widgets"]))
        path = os.path.join(self.dir, "dash.mbw")
        app.save_workspace(path=path)
        keep = json.loads(json.dumps(app.cfg["dashboard"]))
        win.remove()
        win.sel = app.cfg["dashboard"]["pages"][0]["widgets"][0]["id"]
        win.remove()
        self.assertEqual(app.cfg["dashboard"]["pages"][0]["widgets"], [])
        app.open_workspace(path)
        self.pump()
        self.assertEqual(app.cfg["dashboard"], keep)
        self.assertTrue(app.dash_win and app.dash_win.alive())  # it was open when saved
        win = app.dash_win
        win.draw()
        self.assertEqual(len(win.rects), 2)

    def test_3_pages(self):
        app = self.app
        win = app.open_dashboard()
        d = lambda: app.cfg["dashboard"]
        self.assertEqual(len(win.tab_btns), 1)
        first = d()["pages"][0]
        n0 = len(first["widgets"])
        i = win.add_page("Meters")
        self.assertEqual((i, d()["active"], len(d()["pages"])), (1, 1, 2))
        self.assertEqual(len(win.tab_btns), 2)
        self.assertIn("Meters", win.tab_btns[1].cget("text"))
        self.assertEqual(win.pg["page"], first["page"])  # looks like the page it was made from
        win.draw()
        self.assertTrue(any("No widgets yet" in t for t in self.texts(win.cv)))
        self.assertFalse(win.rename_page(1, "  "))
        self.assertFalse(win.rename_page(1, d()["pages"][0]["name"].upper()))  # duplicate name
        self.assertTrue(win.rename_page(1, "Power"))
        # a widget moves from page 1 to "Power"
        win.goto(0)
        wid = d()["pages"][0]["widgets"][0]["id"]
        win.sel = wid
        self.assertTrue(win.move_to_page(1))
        self.assertEqual(len(d()["pages"][0]["widgets"]), n0 - 1)
        self.assertEqual(d()["pages"][1]["widgets"][0]["id"], wid)
        # a new widget on page 2 gets an id no page uses yet
        win.goto(1)
        dlg = win.add()
        dlg.v["source"].set("Meter")
        dlg._fill_points()
        dlg.v["point"].set("Address 2")
        self.assertTrue(dlg.ok())
        self.assertEqual(len(dash_ids := [w["id"] for p in d()["pages"] for w in p["widgets"]]), len(set(dash_ids)))
        # per-page layout
        win.colvar.set("5")
        win._layout_changed()
        self.assertEqual((d()["pages"][1]["columns"], d()["pages"][0]["columns"]), (5, 2))
        # duplicate page copies widgets with new ids
        j = win.add_page(copy_of=1)
        self.assertEqual(d()["pages"][j]["name"], "Power copy")
        self.assertEqual(len(d()["pages"][j]["widgets"]), 2)
        ids = [w["id"] for p in d()["pages"] for w in p["widgets"]]
        self.assertEqual(len(ids), len(set(ids)))
        win.move_page(j, -1)
        self.assertEqual([p["name"] for p in d()["pages"]][1:], ["Power copy", "Power"])
        self.assertTrue(win.delete_page(1, confirm=False))
        self.assertEqual([p["name"] for p in d()["pages"]][1:], ["Power"])
        # Ctrl+PgDn wraps, saved in settings
        win.goto(d()["active"] + 1)
        self.assertEqual(d()["active"], 0)
        saved = json.load(open(self.MB.SETTINGS_FILE, encoding="utf-8"))
        self.assertEqual([p["name"] for p in saved["dashboard"]["pages"]][1:], ["Power"])
        # rotation switches pages without writing the settings, and waits while a dialog is open
        win.rotvar.set("5 s")
        win._rotate_changed()
        self.assertEqual(d()["rotate_s"], 5)
        mtime = os.path.getmtime(self.MB.SETTINGS_FILE)
        win.last_switch = time.time() - 6
        dlg = win.edit() if win.sel else win.add()
        self.assertFalse(win._rotate_due(time.time()))
        dlg.cancel()
        self.assertTrue(win._rotate_due(time.time()))
        time.sleep(0.05)
        win._tick()
        self.assertEqual(d()["active"], 1)
        self.assertEqual(os.path.getmtime(self.MB.SETTINGS_FILE), mtime)
        win.rotvar.set("Off")
        win._rotate_changed()
        # the last page cannot be deleted
        while len(d()["pages"]) > 1:
            self.assertTrue(win.delete_page(0, confirm=False))
        self.assertFalse(win.delete_page(0, confirm=False))

    def test_3a_auto_build_and_view(self):
        app = self.app
        lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "presets", "library", "eastron_sdm120.json")
        app.devices.append(M.norm_device({"name": "SDM", "conn": {"mode": "TCP", "host": "127.0.0.1", "port": "1"},
                                          "unit": "2", "preset": lib}))
        try:
            win = app.open_dashboard()
            d = lambda: app.cfg["dashboard"]
            n_before = len(d()["pages"])
            dlg = win.auto_build()
            self.assertEqual(set(dlg.info), {"", "Meter", "SDM"})
            self.assertFalse(dlg.use[""].get())   # main window not connected and no preset: not ticked
            self.assertIn("Makes 2 pages", dlg.l_sum.cget("text"))
            dlg.use["Meter"].set(False)
            dlg.refresh()
            self.assertIn("Makes 1 page ", dlg.l_sum.cget("text"))
            self.assertTrue(dlg.build())
            self.assertFalse(dlg.w.winfo_exists())
            self.assertEqual(len(d()["pages"]), n_before + 1)
            pg = d()["pages"][d()["active"]]
            self.assertEqual(pg["name"], "SDM")
            self.assertTrue(pg["widgets"] and all(w["source"] == "SDM" for w in pg["widgets"]))
            pr, _ = app.device_preset(app.dev_by_name("SDM"))
            shown = {w["point"] for w in pg["widgets"]}
            self.assertEqual(shown, {p.name for p in pr.points if p.group != "config" and p.access != "w"})
            self.assertEqual(pg["widgets"][-1]["unit"], "kvarh")  # energy counters at the end
            saved = json.load(open(self.MB.SETTINGS_FILE, encoding="utf-8"))
            self.assertEqual(len(saved["dashboard"]["pages"]), n_before + 1)
            # replace: only the built pages stay
            dlg = win.auto_build()
            dlg.mode.set("replace")
            dlg.refresh()
            self.assertTrue(dlg.build(confirm=False))
            self.assertEqual([p["name"] for p in d()["pages"]], ["Meter", "SDM"])
            # view mode: controls hidden, no editing, Esc goes back
            win.set_view("window")
            self.pump()
            self.assertFalse(win.tb.winfo_ismapped())
            self.assertFalse(win.pf.winfo_ismapped())
            self.assertIsNone(win.add())
            self.assertIsNone(win.auto_build())
            win.sel = d()["pages"][d()["active"]]["widgets"][0]["id"]
            win.set_view("full")
            self.assertIsNone(win.sel)
            win.draw()
            self.assertTrue(any("1 / 2" in t for t in self.texts(win.cv)))
            self.assertTrue(any("Esc" in t for t in self.texts(win.cv)))
            win.w.event_generate("<Right>", when="now")
            self.assertEqual(d()["active"], 1)
            win.set_view(None)
            self.pump()
            self.assertTrue(win.tb.winfo_ismapped())
            self.assertTrue(win.pf.winfo_ismapped())
            self.assertFalse(bool(int(win.w.attributes("-fullscreen"))))
            self.assertIsNotNone(win.auto_build().close() or True)
        finally:
            app.devices = app.devices[:1]

    def test_4_close(self):
        app = self.app
        win = app.open_dashboard()
        self.pump(0.6)
        self.assertIsNotNone(win.job)
        win.close()
        self.assertFalse(win.alive())
        self.assertIsNone(win.job)
        self.pump(0.6)  # no redraw job of a closed window may still run


if __name__ == "__main__":
    unittest.main()
