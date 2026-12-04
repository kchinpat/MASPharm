"""A scanner types into whatever has the focus. Scans reach the scan field of
the step showing without tapping it first, never press a step's button, and
2D GS1 codes keep the separators the scanner sends as Ctrl+]."""
import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from pharm import dialogs
from pharm.app import App
from pharm.catalog import Catalog
from pharm.hardware import Simulator
from pharm.store import Store
from test_inventory import PRODUCT

GTIN = "00001234567895"  # PRODUCT's UPC 001234567895 as a GS1 GTIN-14
# A Data Matrix with FNC1 after the lot. Without the separator the lot would
# read "LOT721SER9" and the serial would be lost.
DATA_MATRIX = f"]d201{GTIN}1799123110LOT7\x1d21SER9"
KEYSYMS = {"(": "parenleft", ")": "parenright", "-": "minus", "]": "bracketright"}


class ScanAnywhereTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Desktop Tcl/Tk is unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        directory = Path(self.temp.name)
        patch("pharm.app.fetch_photo", side_effect=ValueError("No photo in tests.")).start()
        self.addCleanup(patch.stopall)
        catalog = directory / "packages.json"
        catalog.write_text(json.dumps([{"generic_name": PRODUCT["generic_name"],
                                        "packaging": [{"package_ndc": PRODUCT["ndc"]}],
                                        "openfda": {"upc": ["001234567895"]}}]))
        self.app = App(self.root, Store(directory / "inventory.sqlite3"), Catalog(catalog), Simulator())
        self.addCleanup(self.app.executor.shutdown, wait=True)
        # The app's own steps are stubbed; tests that need a real step call dialogs directly.
        self.messages = patch("pharm.app.dialogs").start()
        self.root.update()
        self.root.focus_force()
        self.root.update()

    def scan(self, code, enter=True):
        """Type `code` key by key as a keyboard-wedge scanner does."""
        for char in code:
            widget = self.root.focus_get() or self.root
            if char == "\x1d":
                widget.event_generate("<Control-bracketright>")
            else:
                widget.event_generate("<KeyPress>", keysym=KEYSYMS.get(char, char))
        if enter:
            (self.root.focus_get() or self.root).event_generate("<Return>")
        self.root.update()

    def stock(self):
        store, actor = self.app.store, self.app.operator
        operation = store.begin("load", 1, 2, PRODUCT, actor)
        store.access(operation, actor)
        store.finish(operation, actor, closed=True)
        self.app.home()
        self.root.update()

    def button(self, parent, text):
        pending = [parent]
        while pending:
            widget = pending.pop()
            pending.extend(widget.winfo_children())
            if widget.winfo_class() == "TButton" and widget.cget("text").lower() == text.lower():
                return widget
        self.fail(f"No {text} button")

    def during_step(self, action):
        """Run `action(prompt)` once the next guided step shows, while it waits."""
        def run():
            if self.app.prompt is None:
                self.root.after(10, run)
                return
            self.root.update()
            action(self.app.prompt)
        self.root.after(10, run)

    def pump(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)

    def test_a_2d_code_scanned_with_the_focus_on_a_button_dispenses_from_its_drawer(self):
        self.stock()
        self.button(self.app.content, "Unload drawer").focus_set()
        self.root.update()
        self.messages.askinteger.return_value = None
        self.scan(DATA_MATRIX)
        self.assertEqual("Dispense", self.messages.askinteger.call_args.args[0])
        self.assertEqual(("drawer", 1, ""), (self.app.view, self.app.selected, self.app.scan.get()))

    def test_a_scan_with_nothing_focused_opens_the_load_form_with_the_separated_lot(self):
        self.root.focus_set()
        self.scan(DATA_MATRIX)
        self.assertEqual("load", self.app.view)
        fields = self.app.load_form["fields"]
        self.assertEqual((PRODUCT["generic_name"], "LOT7", "2099-12-31"),
                         tuple(fields[k].get() for k in ("generic_name", "lot", "expiry_date")))

    def test_a_scan_on_the_load_form_replaces_the_last_one_from_any_button(self):
        self.app.loading(1)
        self.root.update()
        form = self.app.load_form
        form["scan"].insert(0, "9999999999")
        form["lookup"].focus_set()
        self.root.update()
        self.scan(PRODUCT["ndc"])
        self.assertEqual(PRODUCT["ndc"], form["scan"].get())
        self.assertEqual(PRODUCT["generic_name"], form["fields"]["generic_name"].get())

    def test_typing_in_a_form_field_stays_in_that_field(self):
        self.app.loading(1)
        self.root.update()
        lot = self.app.load_form["fields"]["lot"]
        lot.focus_set()
        self.root.update()
        self.scan("LOT9", enter=False)
        self.assertEqual(("LOT9", ""), (lot.get(), self.app.load_form["scan"].get()))

    def test_a_scan_with_the_focus_on_a_steps_button_goes_into_its_field(self):
        def scan_from_cancel(prompt):
            self.button(prompt.footer, "Cancel").focus_set()
            self.root.update()
            self.scan(DATA_MATRIX)
        self.during_step(scan_from_cancel)
        answer = dialogs.askstring("Verify package", "Scan item 1 of 1", parent=self.root, scan=True)
        self.assertEqual(DATA_MATRIX, answer)

    def test_a_scan_cannot_press_the_button_of_a_step_that_takes_none(self):
        focused = []

        def scan_then_cancel(prompt):
            accept = self.button(prompt.footer, "Unload drawer")
            self.scan(PRODUCT["ndc"])
            focused.append(self.root.focus_get() is accept)  # parked while the scan is typed
            self.pump(0.15)
            focused.append(self.root.focus_get() is accept)  # then given back
            prompt.close(False)
        self.during_step(scan_then_cancel)
        with patch("pharm.app.SCAN_HOLD_MS", 30):
            answer = dialogs.askyesno("Unload", "Remove all stock from drawer 1?", parent=self.root,
                                      yes="Unload drawer", no="Cancel", danger=True)
        self.assertEqual((False, [False, True]), (answer, focused))


if __name__ == "__main__":
    unittest.main()
