import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest

import desktop_app as core
import qt_ui as ui


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ui.QApplication.instance() or ui.QApplication([])
        ui.configure(cls.app)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        swap = patch.object(core, "PROFILE_ROOT", Path(folder.name) / "profile")
        swap.start()
        self.addCleanup(swap.stop)
        self.w = ui.CalculatorApp()
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def test_edit_missing_and_calculate(self):
        w = self.w
        w.output.setEditText("Plate")
        w.machine.setEditText("Press")
        w.preferred.setChecked(True)
        w.inputs[0][1].setEditText("Water")
        w.inputs[0][3].setCurrentText("mB")
        w.save_recipe()
        original = w.profile.recipes[0].id
        w.tree.setCurrentItem(w.tree.topLevelItem(0).child(0))
        w.quantity.setText("3")
        w.save_recipe()
        self.assertEqual(w.profile.preferred_routes["plate"], original)
        self.assertEqual(len(w.profile.recipes), 1)
        w.mode.setCurrentText("Missing recipes")
        w.filter()
        w.open_missing(w.tree.topLevelItem(0), 0)
        self.assertEqual(w.output.currentText(), "Water")
        self.assertEqual(w.out_unit.currentText(), "mB")
        w.base.setChecked(True)
        w.save_recipe()
        self.assertEqual(w.tree.topLevelItemCount(), 0)
        w.target.setEditText("Plate")
        w.calculate()
        for _ in range(100):
            QTest.qWait(15)
            if not w.future:
                break
        self.assertIn("Water x1mB", w.chain.toPlainText())
        self.assertEqual(len(core.load_profiles()[0].recipes), 2)

    def test_save_keeps_last_production_target(self):
        w = self.w
        w.output.setEditText("Water")
        w.out_unit.setCurrentText("mB")
        w.save_recipe()
        w.tree.setFocus()
        w.tree.setCurrentItem(w.tree.topLevelItem(0).child(0))
        w.amount.setText("750")
        w.clear()
        w.output.setEditText("Copper")
        w.save_recipe()
        w.output.setFocus()
        self.app.processEvents()
        w.tree.setFocus()
        self.app.processEvents()
        self.assertEqual(w.request()[1:], ("Water", "750", "mB"))
        w.tree.setCurrentItem(w.tree.topLevelItem(0))
        self.assertEqual(w.target.currentText(), "Copper")

    def test_long_recipe(self):
        w = self.w
        for i in range(80):
            w.add_input({"item": f"Ingredient {i}"})
        QTest.qWait(100)
        self.assertGreater(w.scroll.verticalScrollBar().maximum(), 0)
        w.clear()
        self.assertEqual(len(w.inputs), 1)
