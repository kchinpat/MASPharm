"""Demo mode: scanning becomes optional and Menu adds demo medication."""
from datetime import date, timedelta
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from pharm import demo
from pharm.app import ROOT, App, saved_demo
from pharm.catalog import Catalog, identifier
from pharm.hardware import SerialHardware, Simulator
from pharm.photos import cached
from pharm.store import Store, medicine
from test_inventory import PRODUCT

SERIALIZED = "(01)00001234567895(21)BOX-1(17)991231(10)LOT-1"


def empty_cabinet():
    return [dict(id=number, quantity=0, product={}, items=[]) for number in range(1, 5)]


class SampleTests(unittest.TestCase):
    def test_samples_are_valid_unexpired_demo_lots_with_bundled_label_photos(self):
        for sample in demo.SAMPLES:
            product = demo.product(sample)
            medicine(product)  # what a load requires
            self.assertTrue(product["lot"].startswith("DEMO"))
            self.assertGreater(date.fromisoformat(product["expiry_date"]), date.today() + timedelta(days=31))
            self.assertIsNotNone(cached(ROOT / "UI/images", product["ndc"]))

    def test_each_empty_drawer_gets_a_sample_that_no_drawer_holds_yet(self):
        cabinet = empty_cabinet()
        cabinet[1]["product"] = medicine(demo.product(demo.SAMPLES[0]))  # stored without hyphens
        planned = demo.stock(cabinet)
        self.assertEqual([1, 3, 4], [number for number, _, _ in planned])
        held = identifier(demo.SAMPLES[0][0]["ndc"])
        self.assertNotIn(held, [identifier(product["ndc"]) for _, product, _ in planned])
        self.assertNotEqual(held, identifier(demo.next_product(cabinet)["ndc"]))

    def test_more_empty_drawers_than_unused_samples_reuse_them(self):
        self.assertEqual(4, len(demo.stock(empty_cabinet())))
        cabinet = empty_cabinet()
        for drawer, sample in zip(cabinet[:3], demo.SAMPLES[1:]):
            drawer["product"] = demo.product(sample)
        self.assertEqual(demo.SAMPLES[0][0]["ndc"], demo.stock(cabinet)[0][1]["ndc"])


class SkipScanStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "inventory.sqlite3")
        self.actor = self.store.start_local_session()
        product = {**PRODUCT, "lot": "LOT-1"}
        items = [{"product": product, "scan": SERIALIZED, "package_ndc": identifier(PRODUCT["ndc"])}]
        operation = self.store.begin("load", 1, 1, product, self.actor, items=items)
        self.store.access(operation, self.actor)
        self.store.finish(operation, self.actor, closed=True)
        self.operation = self.store.begin("dispense", 1, 1, {}, self.actor)
        self.store.access(self.operation, self.actor)

    def test_a_serialized_box_still_needs_its_scan_outside_demo_mode(self):
        with self.assertRaises(ValueError):
            self.store.verify_one(self.operation, self.actor)

    def test_a_skipped_scan_takes_the_box_and_the_audit_says_so(self):
        self.store.verify_one(self.operation, self.actor, unscanned=True)
        self.store.finish(self.operation, self.actor, closed=True)
        self.assertEqual(0, self.store.compartments()[0]["quantity"])
        event = [e for e in self.store.audit() if e["action"] == "item_confirmed_without_scan"]
        self.assertEqual(["1 (demo mode)"], [e["detail"] for e in event])

    def test_a_skipped_scan_carries_no_barcode(self):
        with self.assertRaises(ValueError):
            self.store.verify_one(self.operation, self.actor, SERIALIZED, unscanned=True)


class DemoModeScreenTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Desktop Tcl/Tk is unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        directory = Path(self.temp.name)
        patch("pharm.app.fetch_photo", side_effect=ValueError("No photo in tests.")).start()
        self.addCleanup(patch.stopall)
        self.app = App(self.root, Store(directory / "inventory.sqlite3"), Catalog(directory / "absent.json"), Simulator())
        self.addCleanup(self.app.executor.shutdown, wait=True)
        self.messages = patch("pharm.app.dialogs").start()

    def menu(self):
        return {entry[0]: entry for entry in self.app.main_menu() if entry}

    def pump_until(self, condition):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not condition():
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(condition())

    def test_demo_mode_starts_off_turns_on_from_the_menu_and_is_remembered(self):
        directory = self.app.store.path.parent
        menu = self.menu()
        self.assertFalse(self.app.demo_mode)
        self.assertIn("Turn on demo mode", menu)
        self.assertEqual((False,), menu["Add demo medication"][2:])
        menu["Turn on demo mode"][1]()
        self.assertTrue(self.app.demo_mode)
        self.assertTrue(saved_demo(directory))
        self.assertEqual((True,), self.menu()["Add demo medication"][2:])
        self.assertIn("Demo mode on", self.app.status_text.get())
        self.menu()["Turn off demo mode"][1]()
        self.assertFalse(saved_demo(directory))

    def test_demo_mode_is_only_offered_in_simulation(self):
        bench = App.__new__(App)
        bench.hardware = SerialHardware("COM3", Mock())
        labels = [entry[0] for entry in bench.main_menu() if entry]
        self.assertNotIn("Turn on demo mode", labels)
        self.assertNotIn("Add demo medication", labels)

    def test_add_demo_medication_stocks_every_empty_drawer(self):
        self.app.demo_mode = True
        self.app.add_demo_stock()
        drawers = self.app.store.compartments()
        self.assertEqual([sample[2] for sample in demo.SAMPLES], [d["quantity"] for d in drawers])
        self.assertEqual(4, len({d["product"]["ndc"] for d in drawers}))
        self.assertTrue(all(d["product"]["lot"].startswith("DEMO") for d in drawers))
        self.assertIsNone(self.app.store.active())
        self.assertIn("drawers 1, 2, 3 and 4", self.app.status_text.get())
        self.app.add_demo_stock()
        self.assertIn("Every drawer already holds stock", self.messages.showinfo.call_args.args[1])

    def test_the_load_form_loads_demo_medication_without_any_scan(self):
        self.app.demo_mode = True
        self.app.loading(2)
        self.root.update()
        self.app.load_form["demo"].invoke()
        fields = self.app.load_form["fields"]
        self.assertEqual(demo.SAMPLES[0][0]["generic_name"], fields["generic_name"].get())
        self.assertTrue(fields["lot"].get().startswith("DEMO"))
        self.messages.askinteger.return_value = 3
        self.messages.askyesno.return_value = True
        self.app.load_form["load"].invoke()
        self.pump_until(lambda: self.app.store.compartments()[1]["quantity"] == 3 and not self.app.store.active())
        self.messages.askstring.assert_not_called()

    def test_the_load_form_has_no_demo_button_outside_demo_mode(self):
        self.app.loading(1)
        self.assertIsNone(self.app.load_form["demo"])

    def test_skipping_the_remaining_load_scans_records_the_boxes_without_barcodes(self):
        path = Path(self.temp.name) / "packages.json"
        path.write_text('[{"generic_name": "%s", "packaging": [{"package_ndc": "%s"}], "openfda": {"upc": ["001234567895"]}}]'
                        % (PRODUCT["generic_name"], PRODUCT["ndc"]))
        self.app.catalog = Catalog(path)
        self.app.demo_mode = True
        self.app.loading(1)
        form = self.app.load_form
        form["scan"].insert(0, SERIALIZED)
        form["lookup"].invoke()
        form["fields"]["unit"].insert(0, "box")
        self.messages.askinteger.return_value = 4
        self.messages.askstring.return_value = self.messages.SKIP
        self.messages.askyesno.return_value = True
        form["load"].invoke()
        self.assertEqual("Skip remaining scans", self.messages.askstring.call_args.kwargs["skip"])
        self.pump_until(lambda: self.app.store.compartments()[0]["quantity"] == 4 and not self.app.store.active())
        self.assertEqual(["", "", "", "BOX-1"], sorted(i["serial"] for i in self.app.store.compartments()[0]["items"]))
        self.assertEqual(1, self.messages.askstring.call_count)


class DemoDispenseTests(unittest.TestCase):
    """The real dispense workflow with its device steps run in place."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = App.__new__(App)
        self.app.store = Store(Path(self.temp.name) / "stock.sqlite3")
        self.app.operator = self.app.store.start_local_session()
        self.app.role, self.app.root = "admin", None
        self.app.hardware = Simulator()
        self.app.catalog = Catalog(Path(self.temp.name) / "absent.json")
        self.app.status_text = type("Status", (), {"set": lambda self, text: None})()
        self.app.home = lambda: None
        self.app.device = lambda action, done, *_: done(action())
        self.messages = patch("pharm.app.dialogs").start()
        self.addCleanup(patch.stopall)
        operation = self.app.store.begin("load", 1, 3, PRODUCT, self.app.operator)
        self.app.store.access(operation, self.app.operator)
        self.app.store.finish(operation, self.app.operator, closed=True)
        self.messages.askinteger.return_value = 2

    def test_skip_scan_dispenses_without_scanning_in_demo_mode(self):
        self.app.demo_mode = True
        self.messages.askstring.side_effect = [self.messages.SKIP, PRODUCT["ndc"]]  # scanning still works
        self.app.dispense(1)
        self.assertEqual("Skip scan", self.messages.askstring.call_args.kwargs["skip"])
        self.assertIsNone(self.app.store.active())
        self.assertEqual(1, self.app.store.compartments()[0]["quantity"])
        actions = [e["action"] for e in self.app.store.audit()]
        self.assertEqual(1, actions.count("item_confirmed_without_scan"))
        self.assertEqual(1, actions.count("item_verified"))

    def test_there_is_no_skip_outside_demo_mode(self):
        self.messages.askstring.return_value = PRODUCT["ndc"]
        self.app.dispense(1)
        self.assertIsNone(self.messages.askstring.call_args.kwargs["skip"])
        self.assertEqual(1, self.app.store.compartments()[0]["quantity"])


if __name__ == "__main__":
    unittest.main()
