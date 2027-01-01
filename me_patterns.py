"""Read-only ME pattern snapshots. Only explicit approvals write a profile."""
from copy import deepcopy
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QLineEdit,
                               QMessageBox, QSplitter, QVBoxLayout)

import desktop_app as core
from qt_ui import button, combo, fill, label, row, table


TYPES = {
    "ae2:crafting_pattern": ("Crafting", "Molecular Assembler"),
    "ae2:processing_pattern": ("Processing", ""),
    "ae2:smithing_table_pattern": ("Smithing", "Smithing Table"),
    "ae2:stonecutting_pattern": ("Stonecutting", "Stonecutter"),
}


def validate(part, ingredient=False):
    if (not isinstance(part, dict) or part.get("unit") not in ("item", "mB")
            or type(part.get("amount")) is not int or not 0 < part["amount"] < 2**53
            or type(part.get("tagged")) is not bool
            or (ingredient and type(part.get("consumed")) is not bool)):
        raise ValueError
    for key in ("item", "id", "returns") if "returns" in part else ("item", "id"):
        text = part[key]
        if not isinstance(text, str) or not text.strip() or len(text) > 512 or not text.isprintable():
            raise ValueError


def unpack(data):
    outputs, inputs = data["outputs"], data["inputs"]
    if not all(isinstance(v, list) and v for v in (outputs, inputs)):
        raise ValueError
    kind, suggestion = TYPES.get(data["definition"], ("Other", ""))
    notes = set()
    if kind == "Other":
        notes.add("Custom pattern")
    if len(outputs) > 1:
        notes.add("One output per recipe")
    for output in outputs:
        validate(output)
        if output["tagged"]:
            notes.add("Tags not saved")
    for options in inputs:
        if not isinstance(options, list) or not options:
            raise ValueError
        if len(options) > 1:
            notes.add("Substitutions")
        for part in options:
            validate(part, True)
            if part["tagged"]:
                notes.add("Tags not saved")
            if "returns" in part:
                notes.add("Check returned items")
    return [(out, inputs, kind, suggestion, sorted(notes)) for out in outputs]


def draft(entry, machine, choices=None):
    output, inputs, _, suggestion, _ = entry
    parts = [{k: part[k] for k in ("item", "unit", "amount", "consumed")}
             for part in (choices or [options[0] for options in inputs])]
    return core.Recipe("", output["item"].strip(), output["amount"], output["unit"],
                       machine.strip() or suggestion, parts)


def signature(recipe):
    *fields, quantities = core.recipe_signature(recipe)
    return (*fields, frozenset(quantities.items()))


def describe(part):
    unit = " mB" if part["unit"] == "mB" else ""
    text = f"{part['amount']}{unit} x {part['item']} ({part['id']})"
    if part["tagged"]:
        text += " [tagged]"
    if "returns" in part:
        text += " -> " + part["returns"]
    return text


class PatternBrowser(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.entries = []
        self.setWindowTitle("ME Patterns | " + owner.profile.name)
        self.resize(940, 650)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search outputs, inputs or registry IDs")
        self.mode = combo(["All patterns", "New", "Existing", "Alternative", "Review"])
        layout.addLayout(row(self.search, self.mode, button("Refresh", self.refresh)))
        pane = QSplitter(Qt.Vertical)
        self.view = table(["Output", "Amount", "Pattern", "Machine", "Status"])
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.parts = table(["Inputs and substitutions"])
        pane.addWidget(self.view)
        pane.addWidget(self.parts)
        pane.setSizes([320, 160])
        layout.addWidget(pane)
        self.notes = label("")
        self.notes.setTextFormat(Qt.PlainText)
        self.notes.setWordWrap(True)
        layout.addWidget(self.notes)
        self.machine = QComboBox()
        self.machine.setEditable(True)
        self.machine.addItems([""] + owner.machine_names())
        self.machine.lineEdit().setPlaceholderText("Use suggestions")
        self.machine.setMinimumWidth(220)
        self.status = label("")
        layout.addLayout(row(label("Machine override"), self.machine, None, self.status))
        self.edit = button("Review in editor", self.review)
        self.approve = button("Approve selected", self.save, "primary")
        layout.addLayout(row(button("Close", self.reject), None, self.edit, self.approve))
        self.search.textChanged.connect(self.filter)
        self.mode.currentIndexChanged.connect(self.filter)
        self.machine.currentTextChanged.connect(self.classify)
        self.view.itemSelectionChanged.connect(self.selection)
        owner.tether.patterns_ready.connect(self.receive)
        self.refresh()

    def refresh(self):
        self.receive("Requesting patterns...")
        self.owner.tether.fetch("patterns")

    def receive(self, error):
        self.preview = None
        self.entries = []
        self.skipped = 0
        if not error:
            for data in self.owner.tether.patterns:
                try:
                    self.entries.extend(unpack(data))
                except (KeyError, TypeError, ValueError):
                    self.skipped += 1
        self.entries.sort(key=lambda e: e[0]["item"].casefold())
        self.terms = [" ".join(describe(p) for group in [[out], *inputs] for p in group).casefold()
                      for out, inputs, *_ in self.entries]
        self.view.clearSelection()
        fill(self.view, [(out["item"], str(out["amount"]) + (" mB" if out["unit"] == "mB" else ""),
                          kind, "", "") for out, _, kind, *_ in self.entries], {1})
        self.classify()
        if error:
            self.status.setText(error)

    def classify(self):
        recipes = self.owner.profile.recipes
        saved = {signature(r) for r in recipes}
        outputs = {core.material_key(r.output, r.output_unit) for r in recipes}
        for i, entry in enumerate(self.entries):
            r = draft(entry, self.machine.currentText())
            state = ("Review" if entry[4] else "Existing" if signature(r) in saved else
                     "Alternative" if core.material_key(r.output, r.output_unit) in outputs else "New")
            self.view.item(i, 3).setText(r.machine or "Choose machine")
            self.view.item(i, 4).setText(state)
        self.filter()

    def filter(self):
        query = self.search.text().casefold()
        for i, term in enumerate(self.terms):
            hidden = query not in term or (self.mode.currentIndex() != 0 and
                                           self.mode.currentText() != self.view.item(i, 4).text())
            self.view.setRowHidden(i, hidden)
        self.selection()

    def selected(self):
        return [idx.row() for idx in self.view.selectionModel().selectedRows()
                if idx.row() < len(self.entries) and not self.view.isRowHidden(idx.row())]

    def selection(self):
        indices = self.selected()
        self.edit.setEnabled(len(indices) == 1)
        self.approve.setEnabled(bool(indices) and all(
            not self.entries[i][4] and (self.machine.currentText().strip() or self.entries[i][3])
            for i in indices) and any(self.view.item(i, 4).text() != "Existing" for i in indices))
        self.status.setText(f"{len(self.entries)} outputs | {len(indices)} selected | {self.skipped} skipped")
        if self.preview == indices:
            return
        self.preview = indices
        self.parts.setRowCount(0)
        self.notes.clear()
        if len(indices) == 1:
            out, inputs, _, _, notes = self.entries[indices[0]]
            self.notes.setText(" | ".join([describe(out), *notes]))
            fill(self.parts, [(describe(group[0]),) for group in inputs], set())
            for i, group in enumerate(inputs):
                if len(group) > 1:
                    self.parts.setCellWidget(i, 0, combo([describe(p) for p in group]))

    def review(self):
        entry = self.entries[self.selected()[0]]
        choices = [group[self.parts.cellWidget(i, 0).currentIndex()] if len(group) > 1 else group[0]
                   for i, group in enumerate(entry[1])]
        recipe = draft(entry, self.machine.currentText(), choices)
        if not self.owner.can_leave_recipe():
            return
        self.owner.load_recipe()
        self.owner.load_recipe(recipe, draft=True)
        self.accept()

    def save(self):
        profile = deepcopy(self.owner.profile)
        known = {signature(r) for r in profile.recipes}
        indices = self.selected()
        added = 0
        for index in indices:
            entry = self.entries[index]
            recipe = draft(entry, self.machine.currentText())
            if entry[4] or not recipe.machine:
                return
            key = signature(recipe)
            if key not in known:
                known.add(key)
                recipe.id = "recipe-" + uuid4().hex
                profile.recipes.append(recipe)
                added += 1
        message = (f"Add {added} recipes to {profile.name}?\n"
                   f"{len(indices) - added} duplicates will be skipped. Existing routes stay unchanged.")
        if added and QMessageBox.question(self, "Approve patterns", message,
                                           QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            if self.owner.persist(profile):
                self.owner.status.setText(f"Imported {added} ME recipes")
                self.classify()
