"""PySide6 desktop interface. Profile storage and scheduling live in desktop_app."""
import math
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from concurrent.futures import Future
from copy import deepcopy
from threading import Event, Thread

from PySide6.QtCore import Qt, QTimer, QStringListModel, Signal, QSettings
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap, QTextCursor, QTextCharFormat, QPalette
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QCompleter, QDialog, QFrame, QRadioButton,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QTableWidget, QTableWidgetItem, QTextEdit, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QAbstractItemView, QLayout, QMenu, QFileDialog, QTabWidget,
)

import desktop_app as core
import tether

GOLD, GREEN, RED = "#e9a323", "#68c47c", "#f06464"
CYAN, BLUE, ORANGE = "#63cecf", "#83baff", "#ffac65"
ROLE = Qt.ItemDataRole.UserRole

STYLE = """
QMenu { background:#222; border:1px solid #494949; padding:4px; }
QMenu::item { padding:6px 20px 6px 26px; }
QMenu::item:selected { background:#61471f; }
QMenu::item:disabled { color:#888; }
QMenu::separator { height:1px; background:#444; margin:4px; }
QWidget { color:#f2f2f2; font:10pt "Segoe UI"; background:transparent; }
QMainWindow, QDialog, QMessageBox, QInputDialog, QToolTip { background:#101010; }
QFrame#panel { background:#191919; border:1px solid #343434; border-radius:6px; }
QLabel#heading { font:600 14pt "Segoe UI"; }
QLabel#sub { font:600 11pt "Segoe UI"; }
QLabel#brand { font:700 17pt "Segoe UI"; color:#e9a323; }
QLabel#muted { color:#b4b4b4; font:9pt "Segoe UI"; }
QLineEdit, QComboBox, QAbstractItemView, QTextEdit {
 background:#111; alternate-background-color:#1e1e1e; border:1px solid #404040;
 border-radius:4px; selection-background-color:#61471f; selection-color:white;
}
QLineEdit,QComboBox { padding:3px 7px; min-height:21px; }
QComboBox QLineEdit { border:none; padding:0px; }
QComboBox QAbstractItemView { background:#191919; color:white; selection-background-color:#61471f; }
QLineEdit:focus,QComboBox:focus,QAbstractItemView:focus,QTextEdit:focus { border-color:#e9a323; }
QPushButton { padding:5px 10px; min-height:18px; border:1px solid #414141;
 border-radius:4px; background:#292929; font-weight:600; }
QPushButton:hover { background:#383838; border-color:#666; }
QPushButton#primary { background:#e9a323; color:#111; border-color:#e9a323; }
QPushButton#primary:hover { background:#ffbd45; }
QPushButton#danger { background:#361d1d; color:#ff9898; border-color:#633; }
QPushButton#danger:hover { background:#582625; }
QPushButton:focus { border-color:#ffcf78; }
QPushButton:pressed,QPushButton#primary:pressed,QPushButton#danger:pressed { background:#704914; color:white; }
QPushButton:disabled,QPushButton#danger:disabled,QPushButton#primary:disabled { background:#242424; color:#828282; border-color:#333; }
QHeaderView::section { background:#292929; color:#ddd; padding:5px; border:none; text-align:left; }
QTreeView::item { min-height:26px; }
QTreeView::item:hover, QTableView::item:hover { background:#3a3020; }
QTextEdit { font:10pt "Consolas"; padding:7px; }
QCheckBox { spacing:5px; }
QRadioButton::indicator { width:12px; height:12px; border:2px solid #777; border-radius:8px; background:#111; }
QRadioButton::indicator:checked { border-color:#805e23; background:#e9a323; }
QLineEdit:disabled { color:#888; background:#202020; }
QCheckBox::indicator { width:15px; height:15px; }
QCheckBox::indicator:unchecked { border:1px solid #777; border-radius:3px; background:#111; }
QCheckBox::indicator:checked { background:#e9a323; border:3px solid #594320; border-radius:3px; width:11px; height:11px; }
QSplitter::handle { background:#101010; }
QSplitter::handle:hover { background:#79551b; }
QScrollArea { border:0; }
QScrollBar:vertical { background:#191919; width:11px; }
QScrollBar:horizontal { background:#191919; height:11px; }
QScrollBar::handle { background:#494949; border-radius:4px; min-height:20px; min-width:20px; }
QScrollBar::add-line,QScrollBar::sub-line { width:0;height:0; }
QScrollBar::add-page,QScrollBar::sub-page { background:none; }
"""


def connection_settings():
    settings = QSettings(QSettings.IniFormat, QSettings.UserScope, "MCCalculator", "connections")
    settings.setFallbacksEnabled(False)
    return settings


def label(text, style="muted"):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(style)
    return w


def button(text, action, style=""):
    b = QPushButton(text)
    b.setObjectName(style)
    b.clicked.connect(lambda: action())
    return b


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(6)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget, 1 if isinstance(widget, Suggest) else 0)
    return layout


def panel():
    w = QFrame()
    w.setObjectName("panel")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(13, 11, 13, 11)
    layout.setSpacing(7)
    return w, layout


def combo(values):
    w = QComboBox()
    w.addItems(values)
    if values == core.UNIT_OPTIONS:
        w.setFixedWidth(76)
    w.setMaxVisibleItems(12)
    return w


def number(value="1"):
    w = QLineEdit(value)
    w.setFixedWidth(85)
    w.setAlignment(Qt.AlignRight)
    return w


def positive(field):
    n = float(field.text())
    if not math.isfinite(n) or n <= 0:
        raise ValueError("Amounts must be finite and greater than zero.")
    return n


class Suggest(QComboBox):
    def __init__(self, owner, unit=None):
        super().__init__()
        self.owner, self.unit = owner, unit
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(95)
        self.matches = QStringListModel(self)
        completion = QCompleter(self.matches, self)
        completion.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        completion.setCaseSensitivity(Qt.CaseInsensitive)
        self.setCompleter(None)
        self.completion = completion
        self.lineEdit().setCompleter(completion)
        self.lineEdit().textEdited.connect(self.suggest)
        self.textActivated.connect(self.sync)
        completion.activated[str].connect(self.choose)

    def choose(self, name):
        self.setEditText(name)
        self.sync(name)

    def options(self):
        if self.unit is None:
            return self.owner.machine_names()
        return self.owner.names.values()

    def sync(self, name):
        if self.unit is not None:
            units = self.owner.units.get(name.strip().lower(), set())
            if len(units) == 1:
                self.unit.setCurrentText(next(iter(units)))

    def suggest(self, text):
        values = core.suggestions(self.options(), text) if text.strip() else []
        self.matches.setStringList(values)
        self.sync(text)
        if values:
            self.completion.complete()
        else:
            self.completion.popup().hide()

    def showPopup(self):
        current = self.currentText()
        values = core.suggestions(self.options(), "")
        if self.count() != len(values) or any(self.itemText(i) != v for i, v in enumerate(values)):
            self.clear()
            self.addItems(values)
        self.setCurrentIndex(self.findText(current, Qt.MatchFixedString))
        self.setEditText(current)
        super().showPopup()
        if self.currentIndex() >= 0:
            self.view().scrollTo(self.model().index(self.currentIndex(), 0), QAbstractItemView.PositionAtCenter)

    def wheelEvent(self, event):
        event.ignore()

    def setEditText(self, text):
        super().setEditText(text)
        self.lineEdit().setCursorPosition(0)


class RecipeTree(QTreeWidget):
    navigated = Signal(object, int)

    def keyPressEvent(self, event):
        before = self.currentItem()
        super().keyPressEvent(event)
        current = self.currentItem()
        if current and current is not before:
            self.navigated.emit(current, 0)


def exact(value):
    value = Fraction(str(value))
    if value.denominator == 1:
        return str(value.numerator)
    with localcontext() as context:
        context.prec = len(str(abs(value.numerator))) + value.denominator.bit_length()
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def context_menu(widget, build):
    def show(pos):
        # A menu action can replace the ingredient row that opened it.
        menu = QMenu(widget.window())
        build(menu, pos)
        if not menu.isEmpty():
            origin = widget.viewport() if isinstance(widget, (QAbstractItemView, QTextEdit)) else widget
            menu.exec(origin.mapToGlobal(pos))
        menu.deleteLater()

    widget.setContextMenuPolicy(Qt.CustomContextMenu)
    widget.customContextMenuRequested.connect(show)


def action(menu, title, callback, checked=None):
    entry = menu.addAction(title)
    if checked is not None:
        entry.setCheckable(True)
        entry.setChecked(checked)
    entry.triggered.connect(lambda: callback())
    return entry


def copy_action(menu, title, value):
    action(menu, title, lambda: QApplication.clipboard().setText(value))


def table(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.setMinimumSize(120, 70)
    w.verticalHeader().hide()
    w.verticalHeader().setDefaultSectionSize(26)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    w.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    w.horizontalHeader().setMinimumSectionSize(60)
    w.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    w.setShowGrid(False)
    w.setAlternatingRowColors(True)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return w


def fill(w, rows, numeric):
    w.setRowCount(len(rows))
    for i, values in enumerate(rows):
        for j, value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            cell.setToolTip(str(value))
            if j in numeric:
                cell.setFont(QFont("Consolas", 10))
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            w.setItem(i, j, cell)


def stock_text(amount):
    return "2B+" if amount > 2_000_000_000 else core.compact_amount_text(amount)


class CalculatorApp(QMainWindow):
    preview_ready = Signal(object, object)
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"MCCalculator V{core.APP_VERSION}")
        self.resize(1440, 940)
        self.setMinimumSize(1050, 680)
        self.profiles = core.load_profiles()
        self.inputs = []
        self.future = None
        self.preview_ready.connect(self.show_preview, Qt.QueuedConnection)
        self.revision = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.logo = next((str(p) for p in core.LOGO_PATHS if p.exists()), "")
        if self.logo:
            self.setWindowIcon(QIcon(self.logo))
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 8, 12, 12)
        self.status = label("")
        self.live = label("")
        self.tether = tether.Tether(self)
        self.clear_cache = button("Clear cache", self.clear_profile_cache)
        self.clear_cache.setToolTip("Remove saved calculations for the active profile")
        root.addLayout(row(label("MCCalculator", "brand"), label("  Production Chain Calculator"), self.clear_cache,
                           None, self.live, self.status, label(f"   V{core.APP_VERSION}", "sub")))
        split = QSplitter()
        root.addWidget(split)
        main = QSplitter(Qt.Vertical)
        split.addWidget(self.sidebar())
        split.addWidget(main)
        main.addWidget(self.editor())
        main.addWidget(self.calculator())
        for s in (main, split):
            s.setChildrenCollapsible(False)
            s.setHandleWidth(9)
        main.setSizes([370, 510])
        split.setSizes([340, 1100])
        split.setStretchFactor(1, 1)
        self.load_profile(next((i for i, p in enumerate(self.profiles) if p.recipes), 0))
        for p in self.profiles:
            if p.problems:
                QMessageBox.warning(self, "Read-only profile", p.name + "\n" + "\n".join(p.problems))

    def connection_key(self):
        return "instances/" + core.digest(self.profile.id)

    def can_receive(self, path):
        folder = connection_settings().value(self.connection_key(), "", type=str)
        return (folder and tether.endpoint(folder) == path and not self.profile.problems
                and not QApplication.activeModalWidget() and self.recipe_state() == self.saved_form)

    def refresh_connection(self):
        settings = connection_settings()
        linked = settings.value(self.connection_key(), "")
        standalone = not linked or settings.value("standalone/" + self.profile.id, False, type=bool)
        for widget in (self.live,
                       self.me_inventory, self.me_patterns, self.use_me):
            widget.setVisible(not standalone)
        if standalone:
            self.use_me.setChecked(False)
            self.me_mode.hide()
        self.connection.setText("Modpack connection" if linked else "Link modpack")
        self.connection.setToolTip(str(linked) if linked else "Select a CurseForge instance")
        enabled = False
        hint = "Link a modpack first"
        if linked and not standalone:
            try:
                core.install_target(linked)
                enabled = True
                hint = "Manage MCCalculator Connect in the linked instance"
            except (OSError, ValueError) as error:
                hint = str(error)
        self.install_notice.setText("Unsupported" if linked else "No modpack linked")
        self.install_notice.setToolTip(hint)
        self.install_notice.setVisible(not linked or (not standalone and not enabled))
        for control in (self.install, self.update_connect, self.uninstall):
            control.setVisible(enabled)
            control.setEnabled(enabled)
            control.setToolTip(hint)
        self.tether.bind(linked if enabled else None)

    def install_companion(self, action="Install"):
        folder = connection_settings().value(self.connection_key(), "", type=str)
        if not folder:
            self.refresh_connection()
            return
        try:
            target = core.install_target(folder)
            title = "MCCalculator Connect"
            if action == "Install":
                existing = core.installed_connect(target)
                if existing:
                    QMessageBox.information(self, title, f"Already installed:\n{existing}")
                    return
                prompt = f"Install Connect {core.CONNECT_VERSION} here?\n{target}"
            else:
                snapshot = core.connect_snapshot(target)
                if not snapshot:
                    QMessageBox.information(self, title, "Connect is not installed. Choose Install first.")
                    return
                jar, version, _ = snapshot
                if action == "Update" and not core.can_update(version):
                    QMessageBox.information(self, title, f"Connect {version} is up to date.")
                    return
                change = f" to {core.CONNECT_VERSION}" if action == "Update" else ""
                prompt = (f"{action} Connect {version}{change}?\n{jar}\n\n"
                          "The previous JAR will be backed up outside mods.")
            answer = QMessageBox.question(self, f"{action} {title}",
                f"Close Minecraft before continuing.\n\n{prompt}",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if answer != QMessageBox.Yes:
                return
            current = connection_settings().value(self.connection_key(), "", type=str)
            if current != folder:
                raise ValueError("The modpack link changed. Check the connection and try again.")
            if action == "Install":
                core.install_connect(folder, target)
                result = f"Connect {core.CONNECT_VERSION} installed"
                detail = "Launch Minecraft to load Connect."
            else:
                backup = core.manage_connect(folder, target, snapshot, action)
                result = "Connect updated" if action == "Update" else "Connect uninstalled"
                detail = f"Previous JAR saved at:\n{backup}"
        except (OSError, ValueError) as error:
            self.refresh_connection()
            QMessageBox.warning(self, "Connect installation", str(error))
            return
        self.status.setText(result)
        QMessageBox.information(self, title, f"{result}.\n{detail}")

    def preview_modpack(self, choose=False):
        self.refresh_connection()
        settings = connection_settings()
        key = self.connection_key()
        linked = settings.value(key, "", type=str)
        selecting = choose or not linked
        folder = linked
        if selecting:
            folder = QFileDialog.getExistingDirectory(self, "Select CurseForge instance")
            if not folder:
                return
        title = "Detected instance" if selecting else "Linked instance"
        try:
            details = core.inspect_instance(folder)
        except (OSError, ValueError) as error:
            if selecting:
                QMessageBox.warning(self, "Modpack detection", str(error))
                return
            title = "Linked instance unavailable"
            details = {"Folder": folder, "Issue": str(error)}
        dialog = QDialog(self)
        dialog.setWindowTitle("Modpack connection: " + self.profile.name)
        dialog.setMinimumWidth(460)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(title, "heading"))
        grid = QGridLayout()
        layout.addLayout(grid)
        for i, (caption, value) in enumerate(details.items()):
            grid.addWidget(label(caption), i, 0, Qt.AlignTop)
            field = QLabel()
            field.setTextFormat(Qt.PlainText)
            field.setText(value)
            field.setTextInteractionFlags(Qt.TextSelectableByMouse)
            field.setWordWrap(True)
            field.setMaximumWidth(450)
            grid.addWidget(field, i, 1)
        grid.setColumnStretch(1, 1)
        mute_key = "standalone/" + self.profile.id
        standalone = QCheckBox("Standalone mode")
        standalone.setChecked(settings.value(mute_key, False, type=bool))
        layout.addWidget(standalone)

        def save_mode():
            settings.setValue(mute_key, standalone.isChecked())
            settings.sync()
            if settings.status() != QSettings.NoError:
                QMessageBox.warning(dialog, "Connection", "Could not save standalone mode.")
                return
            self.refresh_connection()
            dialog.accept()

        def apply_link():
            if selecting:
                if not self.profile.has_saved_id:
                    if not self.persist(deepcopy(self.profile)):
                        return
                settings.setValue(key, details["Folder"])
                settings.setValue(mute_key, standalone.isChecked())
            else:
                if QMessageBox.question(dialog, "Unlink modpack",
                                        "Remove this link? Recipes and Minecraft files will stay unchanged.") != QMessageBox.Yes:
                    return
                settings.remove(key)
                settings.remove(mute_key)
            settings.sync()
            if settings.status() != QSettings.NoError:
                QMessageBox.warning(dialog, "Connection", "Could not save local connection settings.")
                return
            self.refresh_connection()
            self.status.setText("Modpack linked" if selecting else "Modpack unlinked")
            dialog.accept()

        if selecting:
            action = "Replace link" if linked else "Link"
            layout.addLayout(row(None, button("Cancel", dialog.reject), button(action, apply_link, "primary")))
        else:
            def relink():
                dialog.reject()
                self.preview_modpack(True)

            layout.addLayout(row(button("Unlink", apply_link, "danger"), None,
                                 button("Relink", relink), button("Cancel", dialog.reject),
                                 button("Save", save_mode, "primary")))
        dialog.exec()

    def sidebar(self):
        w, box = panel()
        w.setMinimumWidth(306)
        box.addLayout(row(label("Profile", "heading"), None, button("New", self.new_profile)))
        self.profile_list = combo([])
        self.profile_list.activated.connect(self.switch)
        box.addWidget(self.profile_list)
        box.addLayout(row(button("Rename", self.rename), button("Delete", self.remove_profile, "danger"),
                          button("Save", lambda: self.persist(deepcopy(self.profile))),
                          button("Machines", self.machines)))
        self.connection = button("Link modpack", lambda: self.preview_modpack())
        box.addWidget(self.connection)
        self.install = button("Install", self.install_companion)
        self.update_connect = button("Update", lambda: self.install_companion("Update"))
        self.uninstall = button("Uninstall", lambda: self.install_companion("Uninstall"), "danger")
        box.addLayout(row(self.install, self.update_connect, self.uninstall))
        self.install_notice = label("")
        self.install_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.install_notice.setFixedHeight(30)
        self.install_notice.setStyleSheet("color:#efb749; background:#302716; border:1px solid #614a23; border-radius:4px")
        box.addWidget(self.install_notice)
        box.addSpacing(8)
        self.count = label("")
        box.addLayout(row(label("Recipes", "heading"), None, self.count))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search recipes")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        box.addWidget(self.search)
        self.fields = [QCheckBox(s) for s in ("Outputs", "Inputs", "Machine")]
        for field in self.fields:
            field.clicked.connect(self.filter)
        box.addLayout(row(*self.fields))
        self.mode = combo(["All recipes", "Multiple routes", "Preferred routes", "Base materials", "Missing recipes"])
        self.mode.activated.connect(self.filter)
        box.addWidget(self.mode)
        self.tree = RecipeTree()
        self.tree.setHeaderLabels(["Output", "Routes"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(15)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        # A rebuild can select the first row. Only explicit user actions set the target.
        self.tree.itemClicked.connect(self.activate)
        self.tree.navigated.connect(self.activate)
        self.tree.itemActivated.connect(self.open_missing)
        self.tree.itemActivated.connect(self.activate)
        context_menu(self.tree, self.recipe_menu)
        box.addWidget(self.tree, 1)
        if self.logo:
            mark = QLabel()
            mark.setPixmap(QPixmap(self.logo).scaled(112, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            box.addWidget(mark, 0, Qt.AlignCenter)
        return w

    def editor(self):
        w, box = panel()
        self.editor_title = label("Add recipe", "heading")
        box.addLayout(row(self.editor_title, None, button("Clear", self.clear)))
        self.out_unit = combo(core.UNIT_OPTIONS)
        self.output = Suggest(self, self.out_unit)
        self.quantity = number()
        self.machine = Suggest(self)
        grid = QGridLayout()
        for i, (title, field) in enumerate([("Output item", self.output), ("Amount", self.quantity),
                                           ("Unit", self.out_unit), ("Machine or process", self.machine)]):
            grid.addWidget(label(title), 0, i)
            grid.addWidget(field, 1, i)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(3, 2)
        box.addLayout(grid)
        self.preferred = QCheckBox("Desired route")
        self.base = QCheckBox("Treat output as base material")
        self.guaranteed = QRadioButton("Guaranteed")
        self.chance_enabled = QRadioButton("Chance")
        self.chance_enabled.setToolTip("Chance of receiving the full output per attempt. Results are estimates.")
        self.chance = number("")
        self.chance.setFixedWidth(66)
        self.chance.setEnabled(False)
        self.chance_enabled.toggled.connect(self.chance.setEnabled)
        box.addLayout(row(self.guaranteed, self.chance_enabled, self.chance, label("%"),
                          None, self.preferred, self.base))
        self.input_title = label("Inputs", "sub")
        box.addLayout(row(self.input_title, None, button("+ Add input", self.add_input)))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(48)
        container = QWidget()
        self.lines = QVBoxLayout(container)
        self.lines.setSizeConstraint(QLayout.SetMinAndMaxSize)
        self.lines.setContentsMargins(0, 0, 2, 0)
        self.lines.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(container)
        box.addWidget(self.scroll, 1)
        self.delete_button = button("Delete recipe", self.delete_recipe, "danger")
        box.addLayout(row(None, self.delete_button, button("Save recipe", self.save_recipe, "primary")))
        return w

    def calculator(self):
        w, box = panel()
        self.estimate = label("", "sub")
        self.estimate.setStyleSheet("color:" + GREEN)
        self.use_me = QCheckBox("Use ME inventory")
        self.me_mode = combo(["Target stock", "Additional production"])
        self.me_mode.setVisible(False)
        self.use_me.toggled.connect(self.me_mode.setVisible)
        self.waiting_me = False
        self.tether.inventory_ready.connect(self.me_received)
        box.addLayout(row(label("Calculate production", "heading"), None, self.estimate))
        self.me_inventory = button("ME Inventory", self.inventory_dialog)
        self.me_patterns = button("ME Patterns", self.pattern_dialog)
        self.monitor = QCheckBox("Live planning")
        self.reoptimise = button("Reoptimise", self.rebuild_blueprint)
        self.reoptimise.setToolTip("Choose routes using current ME stock and save the new blueprint")
        self.reoptimise.hide()
        self.interval = combo(["5 s", "15 s", "30 s", "60 s"])
        self.interval.setCurrentIndex(1)
        self.monitor_timer = QTimer(self)
        self.monitor_timer.timeout.connect(self.poll_stock)
        self.interval.currentIndexChanged.connect(self.set_interval)
        self.set_interval()
        self.session = None
        self.running_session = None
        self.monitor_status = label("")
        self.monitor_status.setWordWrap(True)
        box.addLayout(row(self.me_inventory, self.me_patterns, self.use_me, self.me_mode,
                          self.monitor, self.interval, self.reoptimise, None))
        self.target_unit = combo(core.UNIT_OPTIONS)
        self.target = Suggest(self, self.target_unit)
        self.target.lineEdit().setPlaceholderText("Desired item")
        self.amount = number()
        self.go = button("Calculate", self.calculate, "primary")
        limit = core.worker_limit()
        self.workers = combo([f"Auto ({limit})"] + [str(n) for n in range(1, limit + 1)])
        self.workers.setToolTip("Maximum scheduling workers. Choose 1 to disable multiprocessing.")
        box.addLayout(row(label("Desired item"), self.target, label("Amount"), self.amount,
                          self.target_unit, label("Workers"), self.workers, self.go))
        results = QSplitter()
        box.addWidget(results, 1)
        results.setHandleWidth(10)
        results.setChildrenCollapsible(False)
        tabs = QSplitter(Qt.Vertical)
        tabs.setChildrenCollapsible(False)
        results.addWidget(tabs)
        self.tables = []
        for title, headers in [
            ("Raw requirements", ["Material", "Amount"]),
            ("Crafting workload", ["Output", "Crafts", "Process"]),
            ("Time estimate", ["Process", "Crafts", "Finish (ticks)", "Finish time"])]:
            pane = QWidget()
            layout = QVBoxLayout(pane)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(label(title, "sub"))
            view = table(headers)
            layout.addWidget(view)
            tabs.addWidget(pane)
            self.tables.append(view)
            context_menu(view, lambda menu, pos, table=view: self.result_menu(table, menu, pos))
        self.tables[1].horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 0, 0, 0)
        self.results_tabs = QTabWidget()
        self.results_tabs.tabBar().setExpanding(False)
        layout.addWidget(self.results_tabs)
        self.chain = QTextEdit()
        self.chain.setReadOnly(True)
        context_menu(self.chain, self.chain_menu)
        self.results_tabs.addTab(self.chain, "Supply chain and choices")
        self.progress = table(["Material", "Required", "Stored", "Short", "Progress"])
        self.results_tabs.addTab(self.progress, "Stock progress")
        self.results_tabs.setTabVisible(1, False)
        layout.addWidget(self.monitor_status)
        self.monitor_status.hide()
        self.monitor.toggled.connect(self.monitor_changed)
        self.use_me.toggled.connect(self.monitor_options)
        self.me_mode.currentIndexChanged.connect(self.monitor_options)
        self.monitor_options()
        self.target.currentTextChanged.connect(self.reset_monitor)
        self.amount.textChanged.connect(self.reset_monitor)
        self.target_unit.currentIndexChanged.connect(self.reset_monitor)
        results.addWidget(right)
        results.setSizes([520, 480])
        return w

    def switch(self, index):
        # Qt has already moved the combo. Save must still target the old profile.
        self.profile_list.setCurrentIndex(self.profile_index)
        if index != self.profile_index and self.can_leave_recipe():
            self.load_profile(index)

    def load_profile(self, index):
        self.use_me.setChecked(False)
        self.me_mode.setCurrentIndex(0)
        self.profile_index = index
        self.profile = self.profiles[index]
        self.refresh_connection()
        self.profile_list.clear()
        self.profile_list.addItems([p.name for p in self.profiles])
        self.profile_list.setCurrentIndex(index)
        self.mode.setCurrentIndex(0)
        for field in self.fields:
            field.setChecked(field is self.fields[0])
        self.refresh()
        self.search.clear()
        self.load_recipe()
        self.target.setEditText("")
        self.target_unit.setCurrentIndex(0)
        self.amount.setText("1")
        self.status.setText("Read-only profile" if self.profile.problems else "")

    def refresh(self):
        self.names, self.units, self.missing = core.material_catalog(self.profile)
        self.filter()
        if self.session and self.session.signature == self.session.fingerprint(self.profile):
            return
        self.revision += 1
        self.clear_results()
        if self.session:
            self.rebuild_blueprint(force=False)

    def filter(self):
        tree = self.tree
        expanded = {tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())
                    if tree.topLevelItem(i).isExpanded()}
        tree.clear()
        query = self.search.text().strip().casefold()
        fields = {f.text() for f in self.fields if f.isChecked()}
        if not fields:
            self.fields[0].setChecked(True)
            fields.add("Outputs")
        mode = self.mode.currentText()
        if mode == "Missing recipes":
            for key, (name, unit) in sorted(self.missing.items()):
                if query in name.casefold():
                    node = QTreeWidgetItem(tree, [name, unit])
                    node.setData(0, ROLE, key)
                    node.setForeground(0, QColor(RED))
                    node.setToolTip(0, "Double-click to create a recipe")
        else:
            groups = {}
            for r in self.profile.recipes:
                groups.setdefault(core.material_key(r.output, r.output_unit), []).append(r)
            for key, group in sorted(groups.items()):
                base = key in self.profile.base_materials
                if mode == "Base materials" and not base or mode == "Multiple routes" and len(group) < 2:
                    continue
                preferred = self.profile.preferred_routes.get(group[0].output.lower())
                matches = [r for r in group if core.matches_recipe(r, query, fields)
                           and (mode != "Preferred routes" or r.id == preferred)]
                if not matches:
                    continue
                name = matches[0].output
                node = QTreeWidgetItem(tree, [name, str(len(matches))])
                node.setToolTip(0, name)
                if base:
                    node.setForeground(0, QColor(GOLD))
                for r in sorted(matches, key=lambda x: x.machine.lower()):
                    amount = "x" + core.recipe_amount_text(r.output_amount, r.output_unit)
                    if r.chance is not None:
                        amount += f" ({exact(r.chance)}%)"
                    child = QTreeWidgetItem(node, [r.machine or "Recipe", amount])
                    child.setData(0, ROLE, r.id)
                    child.setToolTip(0, r.label())
                    if preferred == r.id:
                        child.setForeground(0, QColor(GREEN))
                        child.setText(0, "* " + child.text(0))
                node.setExpanded(bool(query) or name in expanded or mode == "Preferred routes")
            if mode == "Base materials":
                for key in sorted(set(self.profile.base_materials) - groups.keys()):
                    name, _, kind = key.rpartition("::")
                    name = self.names.get(name, name)
                    if query in name.casefold():
                        unit = "mB" if kind == "fluid" else "item"
                        node = QTreeWidgetItem(tree, [name, unit])
                        node.setData(0, ROLE + 1, unit)
                        node.setForeground(0, QColor(GOLD))
        self.count.setText(str(tree.topLevelItemCount()) + " shown")

    def activate(self, node, column):
        if self.mode.currentText() == "Missing recipes" or node.data(0, ROLE + 1):
            return
        entry = node.child(0) if node.childCount() else node
        recipe = next((r for r in self.profile.recipes if r.id == entry.data(0, ROLE)), None)
        if recipe:
            # Saving rebuilds the tree, so don't use the old node afterwards.
            if node.parent() and self.edit_id != recipe.id:
                if not self.can_leave_recipe():
                    self.tree.setCurrentItem(None)
                    return
                self.load_recipe(recipe)
            self.target.setEditText(recipe.output)
            self.target_unit.setCurrentText(recipe.output_unit)

    def open_missing(self, node, column):
        if self.mode.currentText() == "Missing recipes":
            key = node.data(0, ROLE)
            self.create_material(*self.missing[key])

    def create_material(self, name, unit):
        if not self.can_leave_recipe():
            return
        key = core.material_key(name, unit)
        if key not in self.profile.base_materials and not any(
                core.material_key(r.output, r.output_unit) == key for r in self.profile.recipes):
            self.load_recipe()
            self.output.setEditText(name)
            self.out_unit.setCurrentText(unit)
            self.saved_form = self.recipe_state()
            self.quantity.setFocus()
            self.quantity.selectAll()

    def recipe_state(self):
        # Compare raw text so incomplete numbers are protected too.
        parts = tuple((item.currentText(), amount.text(), unit.currentText(), keep.isChecked())
                      for _, item, amount, unit, keep in self.inputs)
        return (self.output.currentText(), self.quantity.text(), self.out_unit.currentText(),
                self.machine.currentText(), self.preferred.isChecked(), self.base.isChecked(), parts,
                self.chance.text() if self.chance_enabled.isChecked() else None)

    def can_leave_recipe(self):
        if self.recipe_state() == self.saved_form:
            return True
        choice = QMessageBox.question(
            self, "Unsaved recipe", "Save your recipe changes before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
        if choice == QMessageBox.Save:
            return self.save_recipe()
        return choice == QMessageBox.Discard

    def clear(self):
        if self.can_leave_recipe():
            self.load_recipe()

    def load_recipe(self, recipe=None, *, draft=False):
        self.edit_id = recipe.id if recipe and not draft else None
        self.editor_title.setText("Edit recipe" if self.edit_id else "Add recipe")
        self.delete_button.setEnabled(bool(self.edit_id))
        r = recipe or core.Recipe("", "", 1)
        self.output.setEditText(r.output)
        self.quantity.setText(core.amount_text(r.output_amount))
        self.chance.setText("" if r.chance is None else exact(r.chance))
        (self.guaranteed if r.chance is None else self.chance_enabled).setChecked(True)
        self.out_unit.setCurrentText(r.output_unit)
        self.machine.setEditText(r.machine)
        self.preferred.setChecked(bool(recipe and self.profile.preferred_routes.get(r.output.lower()) == r.id))
        self.base.setChecked(core.material_key(r.output, r.output_unit) in self.profile.base_materials)
        for line, *_ in self.inputs:
            self.lines.removeWidget(line)
            line.deleteLater()
        self.inputs = []
        for part in r.inputs or [{}]:
            self.add_input(part)
        if not draft:
            self.saved_form = self.recipe_state()
        QTimer.singleShot(0, self, lambda: self.scroll.verticalScrollBar().setValue(0))

    def add_input(self, part=None, index=None):
        data = part or {}
        line = QWidget()
        unit = combo(core.UNIT_OPTIONS)
        unit.setCurrentText(data.get("unit", "item"))
        item = Suggest(self, unit)
        item.setEditText(data.get("item", ""))
        item.lineEdit().setPlaceholderText("Ingredient")
        amount = number(core.amount_text(data.get("amount", 1)))
        keep = QCheckBox("Doesn't use")
        keep.setChecked(not data.get("consumed", True))

        def remove():
            if item.currentText().strip() and QMessageBox.question(
                    self, "Remove ingredient", f"Remove {item.currentText()}?") != QMessageBox.Yes:
                return
            self.inputs = [entry for entry in self.inputs if entry[0] is not line]
            self.lines.removeWidget(line)
            line.deleteLater()
            if not self.inputs:
                self.add_input()
            self.input_title.setText(f"Inputs ({len(self.inputs)})")

        layout = row(item, amount, unit, keep, button("Remove", remove, "danger"))
        layout.setContentsMargins(0, 0, 0, 0)
        line.setLayout(layout)
        index = len(self.inputs) if index is None else index
        self.lines.insertWidget(index, line)
        self.inputs.insert(index, (line, item, amount, unit, keep))
        for widget in (line, item, item.lineEdit(), amount, unit, keep, layout.itemAt(4).widget()):
            context_menu(widget, lambda menu, pos, source=widget: self.input_menu(menu, line, remove, source))
        self.input_title.setText(f"Inputs ({len(self.inputs)})")
        if part is None:
            item.setFocus()
            QTimer.singleShot(0, line, lambda: self.scroll.ensureWidgetVisible(line))

    def persist(self, p, new=False):
        if new and not self.can_leave_recipe():
            return False
        try:
            core.save_profile(p)
        except core.SaveError as error:
            QMessageBox.warning(self, "Profile not saved", str(error))
            return False
        if new:
            self.profiles.append(p)
            self.load_profile(len(self.profiles) - 1)
        else:
            index = self.profile_index
            self.profiles[index] = self.profile = p
            self.profile_list.setItemText(index, p.name)
            self.refresh()
        self.status.setText("Profile saved")
        return True

    def new_profile(self):
        name, ok = QInputDialog.getText(self, "New profile", "Profile name")
        if ok and name.strip():
            self.persist(core.Profile(core.make_id("profile"), name.strip()), new=True)

    def rename(self):
        name, ok = QInputDialog.getText(self, "Rename profile", "Profile name", text=self.profile.name)
        if ok and name.strip():
            p = deepcopy(self.profile)
            p.name = name.strip()
            self.persist(p)

    def remove_profile(self):
        if len(self.profiles) == 1:
            QMessageBox.information(self, "Profile", "At least one profile is required.")
            return
        if QMessageBox.question(self, "Remove profile", "Hide this profile until restart? Files stay on disk.") == QMessageBox.Yes:
            if self.can_leave_recipe():
                self.profiles.pop(self.profile_index)
                self.load_profile(0)

    def delete_recipe(self, recipe_id=None):
        recipe_id = recipe_id or self.edit_id
        if self.recipe_state() != self.saved_form:
            QMessageBox.information(self, "Unsaved recipe", "Save or clear your changes before deleting this recipe.")
            return
        if not recipe_id or QMessageBox.question(self, "Delete recipe", "Delete this recipe?") != QMessageBox.Yes:
            return
        p = deepcopy(self.profile)
        p.recipes = [r for r in p.recipes if r.id != recipe_id]
        p.preferred_routes = {k: v for k, v in p.preferred_routes.items() if v != recipe_id}
        if self.persist(p) and recipe_id == self.edit_id:
            self.load_recipe()

    def show_duplicate(self, existing):
        message = QMessageBox(self)
        message.setWindowTitle("Recipe already exists")
        message.setTextFormat(Qt.PlainText)
        message.setText(f"This recipe for {existing.output} already exists in {self.profile.name}.")
        message.setInformativeText("Nothing was saved. Your draft is unchanged.")
        view = message.addButton("View existing", QMessageBox.ActionRole)
        message.setDefaultButton(message.addButton(QMessageBox.Cancel))
        message.exec()
        if message.clickedButton() == view:
            dialog = QDialog(self)
            dialog.setWindowTitle("Saved recipe")
            layout = QVBoxLayout(dialog)
            details = QTextEdit()
            details.setReadOnly(True)
            details.setPlainText(existing.label())
            layout.addWidget(details)
            layout.addLayout(row(None, button("Close", dialog.accept)))
            dialog.resize(480, 300)
            dialog.exec()

    def save_recipe(self):
        try:
            name = self.output.currentText().strip()
            if not name:
                raise ValueError("Output item is required.")
            for _, item, amount, unit, keep in self.inputs:
                if not item.currentText().strip() and (amount.text() != "1" or unit.currentText() != "item" or keep.isChecked()):
                    raise ValueError("Name the unfinished ingredient or remove its row.")
            parts = [dict(item=item.currentText().strip(), amount=positive(amount),
                          unit=unit.currentText(), consumed=not keep.isChecked())
                     for _, item, amount, unit, keep in self.inputs if item.currentText().strip()]
            chance = None
            if self.chance_enabled.isChecked():
                try:
                    chance = float(self.chance.text().strip().removesuffix("%"))
                except ValueError:
                    raise ValueError("Enter a percentage for the output chance.") from None
            r = core.Recipe(self.edit_id or core.make_id("recipe"), name, positive(self.quantity),
                            self.out_unit.currentText(), self.machine.currentText().strip(), parts, chance)
        except ValueError as error:
            QMessageBox.warning(self, "Recipe", str(error))
            return False
        existing = core.duplicate_recipe(self.profile.recipes, r)
        if existing is not None:
            self.show_duplicate(existing)
            return False
        p = deepcopy(self.profile)
        if self.edit_id:
            p.recipes = [r if x.id == r.id else x for x in p.recipes]
        else:
            p.recipes.append(r)
        p.preferred_routes = {k: v for k, v in p.preferred_routes.items() if v != r.id}
        if self.preferred.isChecked():
            p.preferred_routes[name.lower()] = r.id
        base = set(p.base_materials)
        key = core.material_key(name, r.output_unit)
        if self.base.isChecked():
            base.add(key)
        else:
            base.discard(key)
        p.base_materials = sorted(base)
        if not self.persist(p):
            return False
        self.load_recipe(r if self.edit_id else None)
        return True

    def find_material(self, name, uses=False):
        self.mode.setCurrentText("All recipes")
        for field in self.fields:
            field.setChecked(field.text() == ("Inputs" if uses else "Outputs"))
        self.search.setText(name)
        self.filter()
        self.tree.scrollToTop()

    def edit_route(self, recipe):
        if self.edit_id != recipe.id and self.can_leave_recipe():
            self.load_recipe(recipe)

    def calculate_item(self, name, unit):
        self.target.setEditText(name)
        self.target_unit.setCurrentText(unit)
        self.calculate()

    def toggle_flag(self, name, unit, preferred=None):
        key = core.material_key(name, unit)
        editing = core.material_key(self.output.currentText().strip(), self.out_unit.currentText()) == key
        if editing and self.recipe_state() != self.saved_form:
            QMessageBox.information(self, "Unsaved recipe", "Save or clear this recipe before changing its settings.")
            return
        p = deepcopy(self.profile)
        if preferred is None:
            p.base_materials = sorted(set(p.base_materials) ^ {key})
        elif p.preferred_routes.get(name.lower()) == preferred:
            p.preferred_routes.pop(name.lower())
        else:
            p.preferred_routes[name.lower()] = preferred
        if self.persist(p) and editing:
            self.base.setChecked(key in p.base_materials)
            self.preferred.setChecked(bool(self.edit_id and p.preferred_routes.get(name.lower()) == self.edit_id))
            self.saved_form = self.recipe_state()

    def material_actions(self, menu, name, unit, *, browser=False, recipe=None):
        key = core.material_key(name, unit)
        routes = [r for r in self.profile.recipes if core.material_key(r.output, r.output_unit) == key]
        base = key in self.profile.base_materials
        if recipe:
            action(menu, "Edit recipe", lambda: self.edit_route(recipe))
        if browser and routes and not self.future:
            action(menu, "Calculate this item", lambda: self.calculate_item(name, unit))
        if not browser and routes:
            action(menu, "Find recipe", lambda: self.find_material(name))
        if not routes and not base:
            action(menu, "Create missing recipe", lambda: self.create_material(name, unit))
        if browser and recipe:
            menu.addSeparator()
            action(menu, "Desired route", lambda: self.toggle_flag(name, unit, recipe.id),
                   self.profile.preferred_routes.get(name.lower()) == recipe.id)
        if browser or not routes or base:
            action(menu, "Base material" if routes or base else "Set as base material",
                   lambda: self.toggle_flag(name, unit), base if routes or base else None)
        action(menu, "Find recipes using this", lambda: self.find_material(name, True))
        menu.addSeparator()
        copy_action(menu, "Copy item name", name)

    def recipe_menu(self, menu, pos):
        node = self.tree.itemAt(pos)
        if node is None:
            return
        if self.mode.currentText() == "Missing recipes":
            self.material_actions(menu, *self.missing[node.data(0, ROLE)], browser=True)
            return
        if node.data(0, ROLE + 1):
            self.material_actions(menu, node.text(0), node.data(0, ROLE + 1), browser=True)
            return
        entry = node.child(0) if node.childCount() else node
        route = next(r for r in self.profile.recipes if r.id == entry.data(0, ROLE))
        individual = node.childCount() <= 1
        self.material_actions(menu, route.output, route.output_unit, browser=True,
                              recipe=route if individual else None)
        if individual:
            menu.addSeparator()
            action(menu, "Delete recipe", lambda: self.delete_recipe(route.id))

    def input_menu(self, menu, line, remove, source):
        index = next(i for i, entry in enumerate(self.inputs) if entry[0] is line)
        _, item, amount, unit, keep = self.inputs[index]
        def move(offset):
            dest = index + offset
            self.inputs.insert(dest, self.inputs.pop(index))
            self.lines.removeWidget(line)
            self.lines.insertWidget(dest, line)
            self.scroll.ensureWidgetVisible(line)

        action(menu, "Insert ingredient above", lambda: self.add_input(index=index))
        action(menu, "Insert ingredient below", lambda: self.add_input(index=index + 1))
        if index:
            action(menu, "Move up", lambda: move(-1))
        if index + 1 < len(self.inputs):
            action(menu, "Move down", lambda: move(1))
        action(menu, "Doesn't use", keep.toggle, keep.isChecked())
        name = item.currentText().strip()
        if name:
            menu.addSeparator()
            self.material_actions(menu, name, unit.currentText())
        if isinstance(source, QLineEdit):
            menu.addSeparator()
            if source.hasSelectedText():
                action(menu, "Cut", source.cut)
                action(menu, "Copy", source.copy)
            action(menu, "Paste", source.paste)
            action(menu, "Select all", source.selectAll)
        menu.addSeparator()
        action(menu, "Remove ingredient", remove)

    def result_menu(self, table, menu, pos):
        index = table.rowAt(pos.y())
        if not table.rowCount():
            return
        if index >= 0:
            r = table.materials[index]
            if r:
                recipe = next((x for x in self.profile.recipes if x.id == r.get("recipe_id")), None)
                self.material_actions(menu, r["item"], r["unit"], recipe=recipe)
            copy_action(menu, "Copy quantity", table.full_rows[index][1])
        headers = [table.horizontalHeaderItem(i).text() for i in range(table.columnCount())]
        text = "\n".join("\t".join(row) for row in [headers, *table.full_rows])
        copy_action(menu, "Copy entire table", text)

    def chain_menu(self, menu, pos):
        block = self.chain.cursorForPosition(pos).blockNumber()
        r = self.chain_entries.get(block)
        if r:
            self.material_actions(menu, r["item"], r["unit"])
        if self.chain.textCursor().hasSelection():
            action(menu, "Copy selected text", self.chain.copy)
        if not self.chain.document().isEmpty():
            action(menu, "Select all", self.chain.selectAll)

    def machine_names(self):
        names = {r.machine.lower(): r.machine for r in self.profile.recipes if r.machine}
        names.update({m.lower(): m for m in self.profile.machines})
        return sorted(names.values(), key=str.lower)

    def machines(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Machines - " + self.profile.name)
        dialog.resize(680, 460)
        box = QVBoxLayout(dialog)
        view = table(["Machine or process", "Recipes", "Slots", "Ticks / craft"])
        view.setSelectionMode(QAbstractItemView.SingleSelection)
        box.addWidget(view)
        name = QLineEdit()
        slots, ticks = number(), number("")
        box.addLayout(row(label("Machine"), name, label("Slots"), slots, label("Ticks / craft"), ticks))

        original = None

        def new_machine():
            nonlocal original
            original = None
            view.setCurrentCell(-1, -1)
            view.clearSelection()
            name.clear()
            slots.setText("1")
            ticks.clear()
            delete.setEnabled(False)
            reset.setEnabled(False)
            name.setFocus()

        def populate(selected=None):
            rows = []
            for m in self.machine_names():
                capacity, duration = core.machine_settings(self.profile.machines, m)
                count = sum(r.machine.lower() == m.lower() for r in self.profile.recipes)
                rows.append([m, count, capacity, exact(duration) if duration else ""])
            new_machine()
            fill(view, rows, {1, 2, 3})
            for index, values in enumerate(rows):
                if values[0] == selected:
                    view.setCurrentCell(index, 0)
                    break

        def select(i, *_):
            nonlocal original
            if i < 0:
                return
            original = view.item(i, 0).text()
            delete.setEnabled(True)
            reset.setEnabled(any(m.lower() == original.lower() for m in self.profile.machines))
            for field, j in ((name, 0), (slots, 2), (ticks, 3)):
                field.setText(view.item(i, j).text())

        def save(operation="save"):
            old = original
            machine = name.text().strip() if operation == "save" else old
            if not machine:
                QMessageBox.warning(dialog, "Machine", "Enter a machine name.")
                return
            if (not old or old.lower() != machine.lower()) and any(
                    m.lower() == machine.lower() for m in self.machine_names()):
                QMessageBox.warning(dialog, "Machine", "That machine already exists. Select it to edit its settings.")
                return

            p = deepcopy(self.profile)
            if old:
                p.machines = {k: v for k, v in p.machines.items() if k.lower() != old.lower()}
            if operation == "save":
                try:
                    count = int(slots.text())
                    if count < 1:
                        raise ValueError
                    duration = positive(ticks) if ticks.text().strip() else ""
                except ValueError:
                    QMessageBox.warning(dialog, "Machine", "Use positive whole slots and positive ticks or leave ticks empty.")
                    return
                p.machines[machine] = dict(simultaneousCrafts=count, ticksPerCraft=duration)
            if operation == "delete":
                count = sum(r.machine.lower() == old.lower() for r in p.recipes)
                if QMessageBox.question(dialog, "Delete machine",
                        f"Delete {old}? This clears its assignment from {count} saved recipe(s). "
                        "The recipes will be kept.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                machine = ""
            changed = old and operation != "reset" and old != machine
            if changed:
                for recipe in p.recipes:
                    if recipe.machine.lower() == old.lower():
                        recipe.machine = machine
            if not self.persist(p):
                return
            if changed:
                # Update only the machine in the draft and its clean baseline.
                if self.machine.currentText().strip().lower() == old.lower():
                    self.machine.setEditText(machine)
                if self.saved_form[3].strip().lower() == old.lower():
                    self.saved_form = (*self.saved_form[:3], machine, *self.saved_form[4:])
            populate(machine)

        view.currentCellChanged.connect(select)
        delete = button("Delete machine", lambda: save("delete"), "danger")
        reset = button("Clear settings", lambda: save("reset"))
        box.addLayout(row(button("New", new_machine), delete, reset, None,
                          button("Close", dialog.accept), button("Save machine", save, "primary")))
        populate()
        dialog.exec()

    def clear_results(self):
        self.displayed_progress = None
        self.progress.setRowCount(0)
        self.chain_entries = {}
        for view in self.tables:
            view.setRowCount(0)
        self.chain.clear()
        self.estimate.clear()

    def request(self):
        return (self.revision, self.target.currentText().strip(), self.amount.text(), self.target_unit.currentText())

    def plan_request(self):
        return (*self.request(), self.use_me.isChecked(), self.me_mode.currentIndex(),
                self.tether.source if self.use_me.isChecked() else None)

    def pattern_dialog(self):
        from me_patterns import PatternBrowser
        dialog = PatternBrowser(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def inventory_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("ME Inventory")
        dialog.resize(810, 550)
        layout = QVBoxLayout(dialog)
        search = QLineEdit()
        search.setPlaceholderText("Search material or registry ID")
        status = label("")
        view = table(["Material", "Registry ID", "Stored", "Unit", "Planning"])
        view.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

        def refresh():
            status.setText("Requesting inventory...")
            view.setRowCount(0)
            self.tether.fetch()

        def filter_rows():
            query = search.text().casefold()
            for i in range(view.rowCount()):
                view.setRowHidden(i, not any(query in view.item(i, j).text().casefold() for j in (0, 1)))

        def render(error):
            view.setRowCount(0)
            if error:
                status.setText(error)
                return
            rows, stock, stamp = self.tether.snapshot
            status.setText(f"{len(rows)} entries | Updated {stamp}")
            fill(view, [(name, registry, stock_text(int(count)), unit,
                         "Available" if core.material_key(name, unit) in stock else
                         "Tagged" if tagged else "Ambiguous")
                        for name, registry, unit, count, tagged in sorted(rows)], {2})
            filter_rows()

        layout.addLayout(row(search, status, button("Refresh", refresh)))
        layout.addWidget(view)
        search.textChanged.connect(filter_rows)
        self.tether.inventory_ready.connect(render)
        try:
            refresh()
            dialog.exec()
        finally:
            self.tether.inventory_ready.disconnect(render)
            dialog.deleteLater()

    def set_interval(self):
        self.monitor_timer.setInterval(int(self.interval.currentText().split()[0]) * 1000)

    def monitor_options(self):
        enabled = self.use_me.isChecked() and self.me_mode.currentIndex() == 0
        if not enabled:
            self.monitor.setChecked(False)
        self.monitor.setVisible(enabled)
        self.interval.setVisible(enabled and self.monitor.isChecked())

    def reset_monitor(self):
        if self.monitor.isChecked():
            self.monitor.setChecked(False)

    def monitor_changed(self, enabled):
        self.reoptimise.setEnabled(not self.future)
        self.reoptimise.setVisible(enabled)
        self.interval.setVisible(enabled)
        self.results_tabs.setTabVisible(1, enabled)
        self.monitor_status.setVisible(enabled)
        self.monitor_timer.stop()
        if self.session is not None:
            if self.future:
                self.cancel.set()
            if self.waiting_me:
                self.waiting_me = False
                self.go.setText("Calculate")
            self.session = None
        if enabled:
            self.results_tabs.setCurrentIndex(1)
            self.monitor_status.setText("Press Calculate to start monitoring")
            self.progress.setRowCount(0)

    def rebuild_blueprint(self, force=True):
        if not self.monitor.isChecked():
            return
        if not self.session:
            self.calculate()
            if self.session:
                self.session.force = force
            return
        if self.future:
            self.cancel.set()
        self.waiting_me = False
        self.session = core.LivePlan(deepcopy(self.profile), *self.session.target)
        self.session.force = force
        self.monitor_status.setText("Rebuilding blueprint...")
        self.poll_stock()

    def poll_stock(self):
        if not self.session or self.future or self.waiting_me or self.tether.pending:
            return
        if not self.tether.source:
            self.monitor_status.setText("Paused | Last results may be outdated. Waiting for Bridge")
            return
        self.pending = self.plan_request()
        self.reoptimise.setEnabled(False)
        self.waiting_me = True
        self.go.setText("Cancel")
        self.monitor_status.setText("Refreshing ME stock...")
        self.tether.fetch()

    def me_received(self, error):
        if error and self.session:
            self.monitor_status.setText("Paused | Outdated results | " + error)
            if self.future:
                self.cancel.set()
            if self.tether.source and error == "ME link changed":
                QTimer.singleShot(0, self, self.poll_stock)
        if not self.waiting_me:
            return
        self.waiting_me = False
        self.reoptimise.setEnabled(True)
        self.go.setText("Calculate")
        if error or self.pending != self.plan_request():
            self.status.setText(error or "Inputs changed. Calculate again.")
            return
        self.start_plan(self.tether.snapshot)

    def clear_profile_cache(self):
        try:
            core.profile_cache(self.profile).clear()
            self.reset_monitor()
            self.status.setText("Calculation cache cleared")
        except OSError as error:
            QMessageBox.warning(self, "Clear cache", str(error))

    def calculate(self):
        if self.session and (self.waiting_me or self.future):
            self.reset_monitor()
            self.status.setText("Cancelled")
            return
        if self.waiting_me:
            self.waiting_me = False
            self.go.setText("Calculate")
            self.status.setText("Cancelled")
            return
        if self.future:
            self.cancel.set()
            self.status.setText("Cancelling...")
            return
        self.pending = self.plan_request()
        if self.monitor.isChecked():
            if not self.session:
                _, target, _, unit = self.request()
                try:
                    if not target:
                        raise ValueError("Choose a desired item.")
                    amount = core.to_base_amount(positive(self.amount), unit)
                except ValueError as error:
                    QMessageBox.warning(self, "Calculate", str(error))
                    return
                self.clear_results()
                self.session = core.LivePlan(deepcopy(self.profile), target, amount, unit)
                self.monitor_timer.start()
            self.poll_stock()
            return
        if self.use_me.isChecked():
            self.clear_results()
            self.waiting_me = True
            self.go.setText("Cancel")
            self.status.setText("Requesting ME inventory...")
            self.tether.fetch()
            return
        self.start_plan()

    def start_plan(self, snapshot=None):
        _, target, _, unit, _, mode, _ = self.pending
        stock = None
        if snapshot is not None:
            stock = snapshot[1].copy()
            if mode:
                stock.pop(core.material_key(target, unit), None)
        try:
            if not target:
                raise ValueError("Choose a desired item.")
            amount = core.to_base_amount(positive(self.amount), unit)
        except ValueError as error:
            QMessageBox.warning(self, "Calculate", str(error))
            return
        session = self.running_session = self.session
        profile = None if session else deepcopy(self.profile)
        self.clear_cache.setEnabled(False)
        self.reoptimise.setEnabled(False)
        workers = self.workers.currentIndex() or core.worker_limit()
        self.workers.setEnabled(False)
        cancel = self.cancel = Event()
        result = self.future = Future()

        def preview(plan):
            plan["me"] = (snapshot[2], mode, len(snapshot[0]) - len(snapshot[1]))
            self.preview_ready.emit(result, plan)

        def work():
            try:
                if session:
                    plan = session.update(stock, cancel, workers, preview)
                    if plan:
                        plan = dict(plan)
                else:
                    plan = core.calculate_profile(profile, target, amount, unit, cancel, workers, stock)
                if plan and snapshot is not None:
                    plan["me"] = (snapshot[2], mode, len(snapshot[0]) - len(snapshot[1]))
                result.set_result(plan)
            except Exception as error:
                result.set_exception(error)

        if not session:
            self.clear_results()
        else:
            self.monitor_status.setText("Applying blueprint..." if session.recipes else "Loading production blueprint...")
        self.go.setText("Cancel")
        self.status.setText("Updating stock..." if session and session.recipes else "Calculating production...")
        Thread(target=work, daemon=True).start()
        self.timer.start(65)

    def show_preview(self, result, plan):
        if (self.future is not result or self.cancel.is_set() or self.session is not self.running_session
                or self.pending != self.plan_request()):
            return
        self.clear_results()
        self.show_progress(plan)
        self.show_plan(plan)
        self.status.setText("Calculating remaining time...")
        self.monitor_status.setText(f"ME {plan['me'][0]} | Blueprint quantities | Timing pending")

    def closeEvent(self, event):
        if not self.can_leave_recipe():
            event.ignore()
            return
        if self.future:
            self.cancel.set()
        self.reset_monitor()
        self.tether.stop()
        super().closeEvent(event)

    def finish(self):
        if not self.future.done():
            return
        self.timer.stop()
        result, self.future = self.future, None
        self.clear_cache.setEnabled(True)
        self.reoptimise.setEnabled(True)
        self.workers.setEnabled(True)
        self.go.setText("Calculate")
        session, self.running_session = self.running_session, None
        if session and (self.session is not session or self.cancel.is_set()):
            self.status.setText("Live update stopped")
            if self.session and self.session is not session:
                QTimer.singleShot(0, self, self.poll_stock)
            return
        if self.pending != self.plan_request():
            self.status.setText("Inputs changed. Calculate again.")
            return
        try:
            plan = result.result()
        except Exception as error:
            if session:
                self.monitor_timer.stop()
                self.monitor_status.setText("Stopped | Outdated results | " + str(error))
                self.session = None
            self.status.setText("Calculation failed")
            QMessageBox.warning(self, "Calculate", str(error))
            return
        if plan is None:
            self.status.setText("Cancelled")
            return
        if session:
            self.show_progress_time(plan)
            if self.displayed_progress is plan["progress"]:
                self.status.setText("Stock checked")
                return
            self.clear_results()
            self.displayed_progress = plan["progress"]
            self.show_progress(plan)
        self.show_plan(plan)

    def show_progress_time(self, plan):
        def duration(schedule):
            return "Unknown" if schedule["unknown"] else core.format_ticks(schedule["total_ticks"])

        self.monitor_status.setText(f"Checked {plan['me'][0]} | From scratch: {duration(plan['baseline'])}"
                                    f" | Remaining: {duration(plan['schedule'])}")

    def show_progress(self, plan):
        rows = []
        for name, unit, required, available, short in plan["progress"]:
            suffix = " (mB)" if unit != "item" else ""
            percent = int(100 * (required - short) // required)
            rows.append((name + suffix, exact(required), stock_text(available), exact(short), f"{percent}%"))
        fill(self.progress, rows, {1, 2, 3, 4})
        for i, (_, _, _, available, short) in enumerate(plan["progress"]):
            colour = GREEN if not short else GOLD if available else RED
            self.progress.item(i, 4).setForeground(QColor(colour))

    def show_plan(self, plan):
        raw, crafts, timing = self.tables
        fmt = core.compact_amount_text
        schedule = plan["schedule"]
        def quantity(r):
            return core.format_amount_with_unit(r["amount"], r["unit"])

        def ordered(rows):
            return sorted(rows, key=lambda r: r["item"].lower())

        raw.materials = ordered(plan["raw"].values())
        raw.full_rows = [(r["item"], exact(r["amount"]) + (" mB" if r["unit"] != "item" else ""))
                         for r in raw.materials]
        fill(raw, [(r["item"], quantity(r)) for r in raw.materials], {1})
        made = ordered(plan["crafts"].values())
        crafts.materials = made
        crafts.full_rows = [(r["item"], exact(r["amount"]), r["machine"]) for r in made]
        fill(crafts, [(r["item"], fmt(r["amount"]), r["machine"]) for r in made], {1})
        times = [(r["process"], fmt(r["crafts"]), "?" if r["unknown"] else fmt(r["ticks"]),
                  "Unknown" if r["unknown"] else core.format_ticks(r["ticks"])) for r in schedule["processes"]]
        timing.materials = [plan["crafts"][r["recipe_id"]] for r in schedule["processes"]]
        timing.full_rows = [(r["process"], exact(r["crafts"]), "?" if r["unknown"] else exact(r["ticks"]), row[3])
                            for r, row in zip(schedule["processes"], times)]
        if times:
            total = "Unknown" if schedule["unknown"] else core.format_ticks(schedule["total_ticks"])
            self.estimate.setText("Completion: " + total)
            times.append(("Total", fmt(sum(r["crafts"] for r in schedule["rows"])),
                          "?" if schedule["unknown"] else fmt(schedule["total_ticks"]), total))
            timing.materials.append(None)
            timing.full_rows.append(("Total", str(sum(r["crafts"] for r in schedule["rows"])),
                                     "?" if schedule["unknown"] else exact(schedule["total_ticks"]), total))
        fill(timing, times, {1, 2, 3})
        estimated = any(r["chance"] is not None and r["chance"] < 100 for r in made)
        if estimated:
            self.estimate.setText("Estimated " + self.estimate.text().lower())
        info = plan["optimisation"]
        status = "Cancelled - best found" if info["cancelled"] else "Optimal"
        if info["unknown_time"] and not info["cancelled"]:
            status = "Optimal through craft count"
        if plan.get("blueprint"):
            status = "Blueprint applied"
        if info["missing"]:
            status += " (incomplete recipes)"
        self.status.setText("Estimate | " + status if estimated else status)
        cursor = self.chain.textCursor()
        self.chain_entries = {}

        def write(text, colour="#e6e6e6", bold=False):
            style = QTextCharFormat()
            style.setForeground(QColor(colour))
            if bold:
                style.setFontWeight(QFont.Bold)
            cursor.insertText(text, style)

        if plan.get("provisional"):
            write("Blueprint applied | Timing pending\n", GOLD, True)
        if estimated:
            write("Estimate only: actual drops, materials and time may vary.\n", ORANGE, True)
        if "me" in plan:
            stamp, mode, excluded = plan["me"]
            write(f"ME snapshot {stamp} | {self.me_mode.itemText(mode)}\n", CYAN, True)
            if excluded:
                write(f"{excluded} tagged or ambiguous entries excluded.\n", ORANGE)
            if not made and not raw.materials:
                self.estimate.setText("In stock | 0 ticks")
        if not plan.get("blueprint"):
            write(f"Plans evaluated: {info['checked']}   Skipped: {info['pruned']}\n", "#b4b4b4")
        if schedule["unknown"]:
            write("Missing ticks/craft: " + ", ".join(schedule["unknown"]) + "\n", ORANGE)
        for warning in plan["warnings"]:
            write(warning + "\n", ORANGE)
        if made:
            write("\nCrafted processes\n", GREEN, True)
            for r in made:
                self.chain_entries[cursor.blockNumber()] = r
                write(r["item"] + "  ")
                if r["chance"] is not None and r["chance"] < 100:
                    write(f"{fmt(r['amount'])} estimated attempts at {exact(r['chance'])}% in {r['machine'] or 'Recipe'}\n", ORANGE)
                else:
                    write(f"{fmt(r['amount'])} craft(s) in {r['machine'] or 'Recipe'}\n", GREEN)
        for kind, title, colour, suffix in [
                ("stored", "From ME inventory", CYAN, "in stock"),
                ("missing", "No recipe", RED, "no recipe"), ("raw", "Base materials", GOLD, "raw input"),
                ("reusable", "Reusable ingredients", CYAN, "not consumed"), ("surplus", "Surplus materials", BLUE, "surplus")]:
            entries = {}
            for r in plan["chain"]:
                if r["type"] == kind:
                    key = core.material_key(r["item"], r["unit"])
                    entries.setdefault(key, {**r, "amount": 0})["amount"] += r["amount"]
            if kind == "surplus":
                entries = plan["surplus"]
            if entries:
                write("\n" + title + "\n", colour, True)
                for r in ordered(entries.values()):
                    self.chain_entries[cursor.blockNumber()] = r
                    display = quantity(r)
                    if kind == "stored":
                        display = stock_text(r["amount"]) + (" mB" if r["unit"] != "item" else "")
                    write(f"{r['item']} x{display}  ")
                    write(suffix + "\n", colour)
        if plan["choices"]:
            write("\nRoute choices\n", GOLD, True)
            for choice, rid in zip(plan["choices"], plan["choice_ids"]):
                self.chain_entries[cursor.blockNumber()] = plan["crafts"][rid]
                write(choice + "\n")
        self.chain.moveCursor(QTextCursor.Start)


def configure(app):
    app.setStyle("Fusion")
    palette = app.palette()
    for role, colour in [(QPalette.Window, "#191919"), (QPalette.Base, "#111111"),
                         (QPalette.Button, "#292929"), (QPalette.Text, "#f2f2f2"),
                         (QPalette.ButtonText, "#f2f2f2"), (QPalette.WindowText, "#f2f2f2"),
                         (QPalette.Highlight, "#61471f"), (QPalette.HighlightedText, "#ffffff"),
                         (QPalette.ToolTipBase, "#191919"), (QPalette.ToolTipText, "#f2f2f2")]:
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


def run():
    app = QApplication(sys.argv)
    configure(app)
    window = CalculatorApp()
    window.show()
    return app.exec()
