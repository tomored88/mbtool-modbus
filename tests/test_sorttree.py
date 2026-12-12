"""Click-to-sort tables (mbui.common.SortTree) and the cell sort key."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "src"))
import tkinter as tk
import unittest
from tkinter import ttk

import monitor as M
from mbui.common import SortTree


class Key(unittest.TestCase):
    def test_numbers_before_text_empty_last(self):
        cells = ["b", "10", "", "9 ms", "A", "99.5%", "2,5"]
        self.assertEqual(sorted(cells, key=M.sort_key), ["2,5", "9 ms", "10", "99.5%", "A", "b", ""])


class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def make(self):
        t = SortTree(self.root, columns=("name", "n"), show="headings")
        t.heading("name", text="Name")
        t.heading("n", text="N")
        for iid, name, n in (("a", "pump", "10"), ("b", "Fan", "9"), ("c", "valve", "")):
            t.insert("", "end", iid=iid, values=(name, n))
        return t

    def names(self, t):
        return [t.item(i, "values")[0] for i in t.get_children()]

    def test_cycle_asc_desc_original(self):
        t = self.make()
        t.sort_by("name")
        self.assertEqual(self.names(t), ["Fan", "pump", "valve"])
        self.assertEqual(t.heading("name", "text"), "Name ▲")
        t.sort_by("name")
        self.assertEqual(self.names(t), ["valve", "pump", "Fan"])
        self.assertEqual(t.heading("name", "text"), "Name ▼")
        t.sort_by("name")
        self.assertEqual(self.names(t), ["pump", "Fan", "valve"])   # added order
        self.assertEqual(t.heading("name", "text"), "Name")

    def test_numeric_column_and_empty_last_both_ways(self):
        t = self.make()
        t.sort_by("n")
        self.assertEqual(self.names(t), ["Fan", "pump", "valve"])
        t.sort_by("n")
        self.assertEqual(self.names(t), ["pump", "Fan", "valve"])

    def test_order_kept_when_rows_change(self):
        t = self.make()
        t.sort_by("n")
        t.insert("", "end", iid="d", values=("AAA", "1"))
        t.item("c", values=("valve", "5"))
        self.root.update()
        self.assertEqual(self.names(t), ["AAA", "valve", "Fan", "pump"])
        self.assertEqual(t.chrono(), ["a", "b", "c", "d"])

    def test_selection_survives_and_click_on_heading(self):
        t = self.make()
        t.pack()
        self.root.update()
        t.selection_set("a")
        t.sort_by("name")
        self.assertEqual(t.selection(), ("a",))
        t.sort_by("name"); t.sort_by("name")  # back to original
        self.assertEqual(self.names(t), ["pump", "Fan", "valve"])
        t.destroy()


if __name__ == "__main__":
    unittest.main()
