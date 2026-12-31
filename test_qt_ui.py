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
        self.settings_path = str(Path(folder.name) / "connections.ini")
        home = patch.object(Path, "home", return_value=Path(folder.name))
        home.start()
        self.addCleanup(home.stop)
        settings = patch.object(ui, "connection_settings", lambda: ui.QSettings(
            self.settings_path, ui.QSettings.IniFormat))
        settings.start()
        self.addCleanup(settings.stop)
        self.w = ui.CalculatorApp()
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.tether.stop)
        self.w.show()
        self.app.processEvents()

    def test_duplicate_save_preserves_draft_and_other_routes(self):
        w = self.w
        w.output.setEditText("Bone")
        w.machine.setEditText("Press")
        w.inputs[0][1].setEditText("Dust")
        self.assertTrue(w.save_recipe())
        first = w.profile.recipes[0]
        w.load_recipe(first)
        self.assertTrue(w.save_recipe())
        w.load_recipe()
        w.output.setEditText("Bone")
        w.machine.setEditText("Press")
        w.inputs[0][1].setEditText("Dust")
        w.preferred.setChecked(True)
        draft = w.recipe_state()
        with patch.object(w, "show_duplicate") as warning, patch.object(w, "persist") as save:
            self.assertFalse(w.save_recipe())
            warning.assert_called_once_with(first)
            save.assert_not_called()
        self.assertEqual(w.recipe_state(), draft)
        self.assertFalse(w.profile.preferred_routes)
        w.machine.setEditText("Assembler")
        self.assertTrue(w.save_recipe())
        w.load_recipe(w.profile.recipes[1])
        w.machine.setEditText("Press")
        with patch.object(w, "show_duplicate"):
            self.assertFalse(w.save_recipe())
        self.assertEqual([r.machine for r in w.profile.recipes], ["Press", "Assembler"])

    def test_live_link(self):
        import socket
        import json
        import time
        w = self.w
        folder = Path(self.settings_path).parent / "Live pack"
        (folder / "mods").mkdir(parents=True)
        (folder / "minecraftinstance.json").write_text(
            '{"gameVersion":"1.20.1","baseModLoader":{"name":"forge-47.4.29"}}')
        w.persist(core.Profile("live", "Live"), new=True)
        settings = ui.connection_settings()
        settings.setValue(w.connection_key(), str(folder))
        settings.sync()
        w.refresh_connection()
        link = w.tether
        path = link.path
        session = json.loads(path.read_bytes())
        recipe = dict(output=dict(item="Panel", amount=3, unit="item"), machine="Press",
                      preferred=True, base=False, chance=50,
                      inputs=[dict(item="Water", amount=250, unit="mB", consumed=True)])

        def send(action, token=session["token"]):
            msg = dict(protocol=1, token=token, action=action, recipe=recipe)
            with socket.create_connection(("127.0.0.1", link.server.serverPort()), timeout=1) as s:
                s.sendall((json.dumps(msg) + "\n").encode())
                s.settimeout(.01)
                start = time.monotonic()
                while time.monotonic() - start < 2:
                    self.app.processEvents()
                    try:
                        data = s.recv(4096)
                        return json.loads(data)["result"] if data else None
                    except socket.timeout:
                        pass
                self.fail("No tether response")

        self.assertIsNone(send("ping", "wrong"))
        self.assertEqual(send("save"), "Offline. Approve again")
        self.assertEqual(send("ping"), "live")
        w.output.setEditText("Draft")
        self.assertIn("busy", send("save"))
        self.assertEqual(w.output.currentText(), "Draft")
        w.load_recipe()
        recipe["chance"] = 101
        self.assertEqual(send("save"), "Invalid recipe")
        recipe["chance"] = 50
        self.assertEqual(send("save"), "Saved")
        self.assertEqual(send("save"), "Recipe already exists")
        self.assertEqual(len(w.profile.recipes), 1)
        self.assertEqual(w.tree.topLevelItemCount(), 1)
        link.last -= 10
        self.assertEqual(send("save"), "Offline. Approve again")
        w.refresh_connection()
        self.assertIsNone(send("save"))
        self.assertEqual(send("ping", link.token), "live")
        self.assertEqual(len(w.profile.recipes), 1)
        w.load_profile(0)
        self.assertFalse(path.exists())
        self.assertFalse(link.server.isListening())

    def test_install_companion(self):
        w = self.w
        self.assertFalse(w.install.isEnabled())
        self.assertFalse(w.update_connect.isEnabled())
        self.assertFalse(w.uninstall.isEnabled())
        folder = Path(self.settings_path).parent / "Test pack"
        mods = folder / "mods"
        mods.mkdir(parents=True)
        meta = folder / "minecraftinstance.json"
        meta.write_text('{"gameVersion":"1.20.1","baseModLoader":{"name":"forge-47.4.29"}}')
        settings = ui.connection_settings()
        settings.setValue(w.connection_key(), str(folder))
        settings.sync()
        w.refresh_connection()
        self.assertTrue(w.install.isEnabled())
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Cancel):
            w.install.click()
        self.assertEqual(list(mods.iterdir()), [])
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Yes) as confirm, \
                patch.object(ui.QMessageBox, "information") as info, patch.object(ui.QMessageBox, "warning") as warn:
            w.install.click()
            target = mods / core.CONNECT_JAR
            self.assertEqual(target.read_bytes(), (core.ROOT / "companion-mods" / core.CONNECT_JAR).read_bytes())
            w.install.click()
            warn.assert_not_called()
            renamed = target.rename(mods / "renamed.jar")
            w.install.click()
            warn.assert_not_called()
            confirm.assert_called_once()
            self.assertIn("renamed.jar", info.call_args.args[2])
            with self.assertRaises(ValueError):
                core.install_connect(folder, target)
            self.assertEqual(list(mods.iterdir()), [renamed])
            w.update_connect.click()
            self.assertIn("up to date", info.call_args.args[2])
            confirm.assert_called_once()
            confirm.return_value = ui.QMessageBox.Cancel
            w.uninstall.click()
            self.assertTrue(renamed.exists())
            confirm.return_value = ui.QMessageBox.Yes
            w.uninstall.click()
            self.assertFalse(renamed.exists())
            self.assertEqual(len(list(folder.glob("MCCalc-backup-*/*.jar"))), 1)
            self.assertEqual(settings.value(w.connection_key()), str(folder))
            meta.write_text('{"gameVersion":"1.20.1","baseModLoader":{"name":"neoforge-47.4.29"}}')
            with self.assertRaises(ValueError):
                core.install_target(folder)
            w.refresh_connection()
            self.assertFalse(w.install.isEnabled())
            meta.unlink()
            w.refresh_connection()
            self.assertFalse(w.install.isEnabled())

    def test_profile_connections(self):
        w = self.w
        folder = Path(self.settings_path).parent / "Minecraft"
        (folder / "mods").mkdir(parents=True)
        metadata = folder / "minecraftinstance.json"
        metadata.write_text('{"gameVersion":"1.20.1","baseModLoader":{"name":"forge-47"}}')

        def action(text):
            dialog = self.app.activeModalWidget()
            for b in dialog.findChildren(ui.QPushButton):
                if b.text() == text:
                    b.click()
                    return
            dialog.reject()

        def click(text, path):
            with patch.object(ui.QFileDialog, "getExistingDirectory", return_value=str(path)):
                ui.QTimer.singleShot(0, lambda: action(text))
                w.connection.click()

        click("Link", folder / "mods")
        key = w.connection_key()
        self.assertEqual(ui.connection_settings().value(key), str(folder))
        self.assertNotIn(str(folder), (w.profile.directory / "profile.json").read_text())
        w.persist(core.Profile("second", "Other"), new=True)
        self.assertEqual(w.connection.text(), "Link modpack")
        w.profiles = core.load_profiles()
        w.load_profile(next(i for i, p in enumerate(w.profiles) if p.id != "second"))
        self.assertEqual(w.connection.text(), "Modpack connection")
        moved = folder.rename(folder.with_name("Moved"))
        for command, expected in [("Cancel", folder), ("Replace link", moved)]:
            ui.QTimer.singleShot(0, lambda: ui.QTimer.singleShot(0, lambda: action(command)))
            click("Relink", moved)
            self.assertEqual(ui.connection_settings().value(key), str(expected))
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Yes):
            click("Unlink", moved)
        self.assertFalse(ui.connection_settings().contains(key))
        self.assertTrue((moved / metadata.name).exists())

    def click_recipe(self, item):
        tree = self.w.tree
        tree.scrollToItem(item)
        self.app.processEvents()
        QTest.mouseClick(tree.viewport(), ui.Qt.LeftButton, pos=tree.visualItemRect(item).center())

    def menu_actions(self, build, *args):
        menu = ui.QMenu(self.w)
        build(menu, *args)
        return {a.text(): a for a in menu.actions() if not a.isSeparator()}

    def test_missing_menu_and_base_reversal(self):
        w = self.w
        w.output.setEditText("Gear")
        w.inputs[0][1].setEditText("Iron")
        w.save_recipe()
        w.target.setEditText("Unchanged")
        for mode, command in [("Missing recipes", "Set as base material"), ("Base materials", "Base material")]:
            w.mode.setCurrentText(mode)
            w.filter()
            node = w.tree.topLevelItem(0)
            self.assertEqual(node.text(0), "Iron")
            actions = self.menu_actions(w.recipe_menu, w.tree.visualItemRect(node).center())
            actions[command].trigger()
            self.assertEqual(w.tree.topLevelItemCount(), 0)
        self.assertIn("iron::item", w.missing)
        self.assertEqual(w.target.currentText(), "Unchanged")

    def test_ingredient_actions(self):
        w = self.w
        line, item, *_ = w.inputs[0]
        item.setEditText("Iron")
        actions = self.menu_actions(w.input_menu, line, lambda: None, item.lineEdit())
        actions["Insert ingredient above"].trigger()
        self.assertIs(w.inputs[1][0], line)
        actions = self.menu_actions(w.input_menu, line, lambda: None, item.lineEdit())
        actions["Move up"].trigger()
        actions["Doesn't use"].trigger()
        self.assertTrue(w.inputs[0][-1].isChecked())
        self.assertIs(w.lines.itemAt(0).widget(), line)
        actions["Find recipes using this"].trigger()
        self.assertEqual(w.search.text(), "Iron")
        self.assertTrue(w.fields[1].isChecked())

    def test_menu_target_and_unsaved_protection(self):
        w = self.w
        w.output.setEditText("Plate")
        w.save_recipe()
        w.output.setEditText("Draft")
        w.target.setEditText("Other")
        node = w.tree.topLevelItem(0)
        opened = []
        def dismiss():
            popup = ui.QApplication.activePopupWidget()
            if popup:
                opened.extend(a.text() for a in popup.actions())
                popup.close()
        ui.QTimer.singleShot(30, dismiss)
        w.tree.customContextMenuRequested.emit(w.tree.visualItemRect(node).center())
        self.assertIn("Calculate this item", opened)
        self.assertEqual(w.target.currentText(), "Other")
        actions = self.menu_actions(w.recipe_menu, w.tree.visualItemRect(node).center())
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Cancel):
            actions["Edit recipe"].trigger()
        self.assertEqual(w.output.currentText(), "Draft")
        self.assertEqual(w.target.currentText(), "Other")
        actions["Desired route"].trigger()
        self.assertEqual(w.profile.preferred_routes["plate"], w.profile.recipes[0].id)

    def test_result_actions_use_full_values(self):
        w = self.w
        w.output.setEditText("Gear")
        w.inputs[0][1].setEditText("Iron")
        w.save_recipe()
        plan = core.build_best_plan("Gear", 123456789, core.group_recipes(w.profile.recipes))
        w.show_plan(plan)
        self.app.processEvents()
        with patch.object(ui.QApplication, "clipboard") as clipboard:
            for view in w.tables:
                pos = view.visualItemRect(view.item(0, 0)).center()
                actions = self.menu_actions(lambda menu: w.result_menu(view, menu, pos))
                actions["Copy quantity"].trigger()
                clipboard.return_value.setText.assert_called_with("123456789")
                actions["Copy entire table"].trigger()
                self.assertIn("123456789", clipboard.return_value.setText.call_args.args[0])
            actions["Edit recipe"].trigger()
        self.assertEqual(w.edit_id, w.profile.recipes[0].id)
        cursor = w.chain.document().find("Iron")
        w.chain.setTextCursor(cursor)
        actions = self.menu_actions(w.chain_menu, w.chain.cursorRect(cursor).center())
        self.assertIn("Create missing recipe", actions)
        self.assertIn("Copy selected text", actions)

    def test_edit_missing_and_calculate(self):
        w = self.w
        w.output.setEditText("Plate")
        w.machine.setEditText("Press")
        w.preferred.setChecked(True)
        w.inputs[0][1].setEditText("Water")
        w.inputs[0][3].setCurrentText("mB")
        w.save_recipe()
        original = w.profile.recipes[0].id
        self.click_recipe(w.tree.topLevelItem(0).child(0))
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
        self.click_recipe(w.tree.topLevelItem(0).child(0))
        w.amount.setText("750")
        w.clear()
        w.output.setEditText("Copper")
        w.save_recipe()
        w.output.setFocus()
        self.app.processEvents()
        w.tree.setFocus()
        self.app.processEvents()
        self.assertEqual(w.request()[1:], ("Water", "750", "mB"))
        self.click_recipe(w.tree.topLevelItem(0))
        self.assertEqual(w.target.currentText(), "Copper")

    def test_dropdown_survives_automatic_row_selection(self):
        w = self.w
        for name in ("Copper", "Water"):
            w.output.setEditText(name)
            w.save_recipe()
        w.target.showPopup()
        w.target.setCurrentIndex(w.target.findText("Water"))
        w.target.hidePopup()
        w.target_unit.setCurrentText("mB")
        w.amount.setText("750")
        w.output.setEditText("Aluminium")
        w.save_recipe()
        w.tree.setCurrentItem(w.tree.topLevelItem(0))
        w.target.showPopup()
        self.app.processEvents()
        self.assertEqual(w.target.view().currentIndex().data(), "Water")
        w.target.hidePopup()
        self.assertEqual(w.request()[1:], ("Water", "750", "mB"))

    def test_machine_rename_and_delete(self):
        w = self.w
        for output in ("Plate", "Gear"):
            w.output.setEditText(output)
            w.machine.setEditText("Press")
            w.save_recipe()
        w.profile.machines = {"Press": {"ticksPerCraft": 25, "simultaneousCrafts": 2}}
        w.load_recipe(w.profile.recipes[0])
        w.quantity.setText("9")
        with patch.object(ui.QDialog, "exec", autospec=True):
            w.machines()
        dialog = w.findChild(ui.QDialog)
        buttons = {b.text(): b for b in dialog.findChildren(ui.QPushButton)}
        view = dialog.findChild(ui.QTableWidget)
        view.setCurrentCell(0, 0)
        name = next(e for e in dialog.findChildren(ui.QLineEdit) if e.text() == "Press")
        name.setText("Rolling Mill")
        buttons["Save machine"].click()
        saved = core.load_profiles()[0]
        self.assertEqual(w.machine_names(), ["Rolling Mill"])
        self.assertEqual(core.machine_settings(saved.machines, "Rolling Mill"), (2, 25))
        self.assertEqual([r.machine for r in saved.recipes], ["Rolling Mill"] * 2)
        self.assertEqual(w.machine.currentText(), "Rolling Mill")
        self.assertEqual(w.quantity.text(), "9")
        self.assertNotEqual(w.saved_form, w.recipe_state())
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.No):
            buttons["Delete machine"].click()
        self.assertEqual(w.machine_names(), ["Rolling Mill"])
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Yes):
            buttons["Delete machine"].click()
        saved = core.load_profiles()[0]
        self.assertFalse(saved.machines)
        self.assertEqual([r.machine for r in saved.recipes], ["", ""])
        self.assertEqual(w.machine.currentText(), "")
        self.assertEqual(view.rowCount(), 0)

    def test_chance_editor_and_estimate(self):
        w = self.w
        self.assertTrue(w.guaranteed.isChecked())
        self.assertFalse(w.chance.isEnabled())
        w.output.setEditText("Drop")
        w.quantity.setText("3")
        w.chance_enabled.click()
        self.assertTrue(w.chance.isEnabled())
        with patch.object(ui.QMessageBox, "warning"):
            for invalid in ("", "abc", "0", "-1", "101", "nan"):
                w.chance.setText(invalid)
                self.assertFalse(w.save_recipe())
        w.chance.setText("25")
        w.inputs[0][1].setEditText("Ore")
        self.assertTrue(w.save_recipe())
        self.assertTrue(w.guaranteed.isChecked())
        r = core.load_profiles()[0].recipes[0]
        self.assertEqual(r.chance, 25)
        w.load_recipe(r)
        plan = core.build_best_plan("Drop", 4, core.group_recipes([r]))
        w.show_plan(plan)
        self.assertIn("8 estimated attempts at 25%", w.chain.toPlainText())
        self.assertEqual(plan["raw"]["ore::item"]["amount"], 8)
        self.assertEqual(plan["surplus"]["drop::item"]["amount"], 2)
        w.guaranteed.click()
        self.assertNotEqual(w.recipe_state(), w.saved_form)
        self.assertTrue(w.save_recipe())
        self.assertNotIn("outputChance", core.load_profiles()[0].recipes[0].to_dict())

    def test_long_recipe(self):
        w = self.w
        for i in range(80):
            w.add_input({"item": f"Ingredient {i}"})
        QTest.qWait(100)
        self.assertGreater(w.scroll.verticalScrollBar().maximum(), 0)
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Cancel):
            w.clear()
        self.assertEqual(len(w.inputs), 81)
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Discard):
            w.clear()
        self.assertEqual(len(w.inputs), 1)

    def test_switch_saves_to_original_profile(self):
        w = self.w
        w.persist(core.Profile("other", "Second"), new=True)
        w.output.setEditText("Plate")
        for choice in [ui.QMessageBox.Cancel, ui.QMessageBox.Save]:
            w.profile_list.setCurrentIndex(0)
            with patch.object(ui.QMessageBox, "question", return_value=choice):
                w.profile_list.activated.emit(0)
            if choice == ui.QMessageBox.Cancel:
                self.assertEqual(w.profile_list.currentText(), "Second")
                self.assertEqual(w.output.currentText(), "Plate")
        self.assertEqual(w.profile_index, 0)
        self.assertFalse(w.profile.recipes)
        self.assertEqual(core.load_profiles()[0].recipes[0].output, "Plate")

    def test_failed_save_blocks_close(self):
        w = self.w
        w.output.setEditText("Gear")
        w.quantity.setText("-")
        with (patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Save),
              patch.object(ui.QMessageBox, "warning")):
            self.assertFalse(w.close())
            w.quantity.setText("2")
            with patch.object(core, "save_profile", side_effect=core.SaveError("disk full")):
                self.assertFalse(w.close())
            self.assertEqual(w.output.currentText(), "Gear")
            self.assertFalse(w.profile.recipes)
            self.assertTrue(w.close())
        self.assertEqual(core.load_profiles()[0].recipes[0].output_amount, 2)

    def test_switch_recipe_after_saving_draft(self):
        w = self.w
        w.output.setEditText("Plate")
        w.save_recipe()
        w.output.setEditText("Gear")
        with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.Save):
            self.click_recipe(w.tree.topLevelItem(0).child(0))
        self.assertEqual(w.output.currentText(), "Plate")
        self.assertEqual(len(w.profile.recipes), 2)

    def test_reverted_edits_do_not_prompt(self):
        w = self.w
        w.preferred.setChecked(True)
        w.preferred.setChecked(False)
        w.amount.setText("750")
        with patch.object(ui.QMessageBox, "question") as ask:
            self.assertTrue(w.close())
            ask.assert_not_called()
