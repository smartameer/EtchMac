from __future__ import annotations

from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QAction, QColor, QGuiApplication, QKeySequence, QPainter, QPalette
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...appearance import field_colours, install_pointer_cursor
from ...depth_view import DepthView
from ...widgets import (
    ArtworkCard,
    GcodeConsole,
    JobCard,
    LaserAndFeedCard,
    MotionCard,
    PopupField,
    PreviewView,
    RulerWidget,
)
from .editor_page import EditorPage
from .projects_view import ProjectsView
from .sf_symbols import set_symbol_button, sf_icon


class LayoutMixin:
    def _build_interface(self) -> None:
        self.setWindowTitle("EtchMac")
        available = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(1_000, available.width()), min(680, available.height()))
        self.resize(round(available.width() * 0.9), round(available.height() * 0.9))
        self.move(
            available.x() + (available.width() - self.width()) // 2,
            available.y() + (available.height() - self.height()) // 2,
        )

        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(16, 12, 16, 12)
        root_layout.setSpacing(12)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
        sidebar = QWidget()
        sidebar.setMaximumWidth(422)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(12)
        sidebar_layout.addLayout(self._build_top_bar())
        control_panel = self._build_control_panel()
        sidebar_layout.addWidget(control_panel, 1)
        panel = control_panel.widget()
        scrollbar = control_panel.verticalScrollBar()
        scrollbar.ensurePolished()
        sidebar.setMinimumWidth(
            max(
                sidebar_layout.totalMinimumSize().width(),
                max(panel.minimumSizeHint().width(), panel.sizeHint().width()) + scrollbar.sizeHint().width(),
            )
        )
        splitter.addWidget(sidebar)
        splitter.addWidget(self._build_workspace())
        splitter.setStretchFactor(0, 21)
        splitter.setStretchFactor(1, 79)
        splitter.setSizes([round(self.width() * 0.21), round(self.width() * 0.79)])
        root_layout.addWidget(splitter, 1)
        self.setMinimumWidth(sidebar.minimumWidth() + splitter.handleWidth() + self.vertical_ruler.width() + 2 * 16)

        self.projects_view = ProjectsView()
        self.projects_view.open_requested.connect(self.events.open_project_requested)
        self.projects_view.new_requested.connect(self.events.new_playground_requested)
        self.projects_view.project_deleted.connect(self.events.project_deleted)
        self.playground = root
        self.pages = QStackedWidget()
        self.pages.addWidget(self.projects_view)
        self.pages.addWidget(self.playground)
        self.editor = EditorPage()
        self.editor.send_to_playground.connect(self.events.send_to_playground_requested)
        self.pages.addWidget(self.editor)
        self.setCentralWidget(self.pages)
        self._settings = QSettings("EtchMac", "EtchMac macOS")
        self._auto_sleep = self._settings.value("autoSleep", False, type=bool)
        self._theme = self._settings.value("theme", "system", type=str)
        self._solid_pixels = self._settings.value("solidPixels", True, type=bool)
        self._start_with_editor = self._settings.value("startWithEditor", False, type=bool)
        self._apply_theme()
        self._build_menu()
        if self._settings.value("bottomCollapsed", False, type=bool):
            self._set_bottom_collapsed(True)

    def _build_top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(10)

        self.port_combo = PopupField()
        self.port_combo.setMinimumWidth(220)
        self.port_combo.setMaximumWidth(380)
        self.port_combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.port_combo.activated.connect(lambda _index: self.port_combo.clearFocus())
        text_colour = self._icon_colour()
        self.refresh_button = QPushButton()
        self.refresh_button.setIcon(self._symbol_icon("refresh", text_colour))
        self.refresh_button.setToolTip("Rescan serial ports")
        self.refresh_button.clicked.connect(self.events.populate_ports_requested)
        self.connect_button = QPushButton()
        self.connect_button.setObjectName("primaryButton")
        self.connect_button.setIcon(self._symbol_icon("link", QColor(Qt.GlobalColor.white)))
        self.connect_button.setToolTip("Connect to the selected port at 115200 baud")
        self.connect_button.clicked.connect(self.events.toggle_connection_requested)
        bar.addWidget(self.port_combo)
        self.port_segment = self._segment(self.refresh_button, self.connect_button)
        bar.addWidget(self.port_segment)

        self.emergency_button = QPushButton()
        self.emergency_button.setIcon(self._symbol_icon("stop", self._system_tint("red", self.palette())))
        self.emergency_button.setToolTip("Disconnect from the controller")
        self.emergency_button.clicked.connect(self.events.disconnect_requested)
        self.sleep_button = QPushButton()
        set_symbol_button(self.sleep_button, "eye.slash", "Sleep", tooltip="Put the controller to sleep ($SLP)")
        self.sleep_button.clicked.connect(self.events.toggle_sleep_requested)
        self.stop_segment = self._segment(self.emergency_button, self.sleep_button)
        bar.addWidget(self.stop_segment)

        self.alarm_button = QPushButton()
        self.alarm_button.setToolTip("Alarm active: view details and clear with $X")
        self.alarm_button.setAccessibleName("Alarm")
        alarm_icon = sf_icon("bell", QColor("#ff453a"))
        if alarm_icon is None:
            self.alarm_button.setText("Alarm")
        else:
            self.alarm_button.setIcon(alarm_icon)
        self.alarm_button.clicked.connect(self.events.show_alarms_requested)
        self.alarm_segment = self._segment(self.alarm_button)
        self.alarm_segment.setVisible(False)
        bar.addWidget(self.alarm_segment)

        self.fit_button = QPushButton()
        self.fit_button.setIcon(self._symbol_icon("fit", text_colour))
        self.fit_button.setToolTip("Fit the whole path in the preview")
        self.fit_button.clicked.connect(self.events.fit_preview_requested)
        self.fit_button.setVisible(False)
        self.crop_button = QPushButton()
        self.crop_button.setIcon(self._symbol_icon("crop", text_colour))
        self.crop_button.setToolTip("Select the part of the artwork to generate from")
        self.crop_button.clicked.connect(lambda: self.events.toggle_selection_requested.emit("crop"))
        self.crop_button.setVisible(False)
        self.resize_button = QPushButton()
        self.resize_button.setIcon(self._symbol_icon("resize", text_colour))
        self.resize_button.setToolTip("Drag a box to set the new size and regenerate G-code")
        self.resize_button.clicked.connect(lambda: self.events.toggle_selection_requested.emit("resize"))
        self.resize_button.setVisible(False)
        self.depth_button = QPushButton("3D")
        self.depth_button.setCheckable(True)
        self.depth_button.setToolTip("Show the estimated engraving depth in 3D (uncalibrated)")
        self.depth_button.toggled.connect(self.events.depth_view_toggled)
        self.fit_segment = self._segment(self.fit_button, self.crop_button, self.resize_button, self.depth_button)
        self.fit_segment.setVisible(False)

        bar.addStretch(1)
        self.status_chip = QLabel("DISCONNECTED")
        self.status_chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return bar

    def _sync_sleep_button(self) -> None:
        if self.sleeping:
            set_symbol_button(self.sleep_button, "eye", "Wake", tooltip="Wake the controller with a soft reset")
        else:
            set_symbol_button(self.sleep_button, "eye.slash", "Sleep", tooltip="Put the controller to sleep ($SLP)")

    def _build_control_panel(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setMaximumWidth(480)

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)

        layout.addWidget(MotionCard(self))
        layout.addWidget(ArtworkCard(self))
        layout.addWidget(LaserAndFeedCard(self))
        layout.addWidget(JobCard(self))
        layout.addStretch()
        scroll.setWidget(panel)
        return scroll

    def _build_workspace(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
        splitter.addWidget(self._build_preview_panel())
        splitter.addWidget(self._build_bottom_panel())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([max(420, round(self.height() * 0.55)), max(220, round(self.height() * 0.3))])
        self.workspace_splitter = splitter
        return splitter

    def _build_preview_panel(self) -> QWidget:
        container = QWidget()
        container.setObjectName("previewPanel")
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.preview_scene = QGraphicsScene(self)
        self.preview_view = PreviewView(self.preview_scene)
        self.preview_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.preview_view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.preview_view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.preview_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.preview_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.preview_view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.preview_view.selectionChanged.connect(self._on_selection_changed)
        self.preview_view.selectionFinished.connect(self._on_selection_finished)
        self.preview_view.viewChanged.connect(self._update_position_guides)

        self.horizontal_ruler = RulerWidget(self.preview_view, Qt.Orientation.Horizontal)
        self.vertical_ruler = RulerWidget(self.preview_view, Qt.Orientation.Vertical)
        corner = QLabel("mm")
        corner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        corner.setFixedSize(self.vertical_ruler.width(), self.horizontal_ruler.height())

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.addWidget(corner, 0, 0)
        grid.addWidget(self.horizontal_ruler, 0, 1)
        grid.addWidget(self.vertical_ruler, 1, 0)
        self.depth_view = DepthView()
        self.depth_view.setVisible(False)
        grid.addWidget(self.preview_view, 1, 1)
        grid.addWidget(self.depth_view, 1, 1)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 6)
        header.addWidget(self.fit_segment)
        header.addStretch(1)
        header.addWidget(self.status_chip)
        outer.addLayout(header)
        outer.addLayout(grid, 1)
        return container

    def _build_bottom_panel(self) -> GcodeConsole:
        panel = GcodeConsole()

        self.gcode_editor = QTextEdit()
        self.gcode_editor.setAcceptRichText(False)
        self.gcode_editor.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.gcode_editor.setPlaceholderText("Open, generate, or paste G-code here.")
        self.gcode_editor.setFont(self._mono_font())
        self.gcode_editor.textChanged.connect(lambda: self.preview_timer.start())
        self.gcode_editor.textChanged.connect(self._update_controls)
        panel.add_page(self.gcode_editor, "G-code")

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.console.setFont(self._mono_font())
        panel.add_page(self.console, "Console")

        self.panel_toggle = panel.toggle
        self.panel_toggle.clicked.connect(lambda: self._set_bottom_collapsed(not self.bottom_collapsed))
        panel.tab_bar.tabBarClicked.connect(lambda _index: self._set_bottom_collapsed(False))
        self.workspace_tabs = panel
        return panel

    def _set_bottom_collapsed(self, collapsed: bool) -> None:
        if collapsed == self.bottom_collapsed:
            return
        panel = self.workspace_tabs
        splitter = self.workspace_splitter
        if collapsed:
            self._bottom_height = max(panel.height(), 160)
            panel.set_collapsed(True)
            bar_height = panel.header_height()
            panel.setMaximumHeight(bar_height)
            total = sum(splitter.sizes())
            splitter.setSizes([total - bar_height, bar_height])
        else:
            panel.set_collapsed(False)
            panel.setMaximumHeight(16_777_215)
            total = sum(splitter.sizes())
            splitter.setSizes([max(total - self._bottom_height, 160), self._bottom_height])
        splitter.handle(1).setEnabled(not collapsed)
        self.bottom_collapsed = collapsed
        self._settings.setValue("bottomCollapsed", collapsed)

    def _show_bottom_tab(self, widget: QWidget) -> None:
        self._set_bottom_collapsed(False)
        self.workspace_tabs.set_current_widget(widget)

    def _update_edit_actions(self) -> None:
        in_editor = self.pages.currentWidget() is self.editor
        self.edit_menu.menuAction().setVisible(in_editor)
        for action in self.edit_actions:
            action.setEnabled(in_editor)
        self.undo_action.setEnabled(in_editor and self.editor.can_undo())
        self.redo_action.setEnabled(in_editor and self.editor.can_redo())

    def _on_page_changed(self, _index: int) -> None:
        in_playground = self.pages.currentWidget() is self.playground
        self.open_image_action.setEnabled(in_playground)
        self.open_gcode_action.setEnabled(in_playground)
        self.import_project_action.setEnabled(self.pages.currentWidget() is self.projects_view)
        self.playground_menu.menuAction().setVisible(in_playground)
        self.machine_menu.menuAction().setVisible(in_playground)
        self._update_edit_actions()
        self._update_controls()

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        self.open_image_action = QAction("Open Image…", self)
        self.open_image_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        self.open_image_action.triggered.connect(self.events.select_image_requested)
        file_menu.addAction(self.open_image_action)
        self.open_gcode_action = QAction("Open G-code…", self)
        self.open_gcode_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_gcode_action.triggered.connect(self.events.open_gcode_requested)
        file_menu.addAction(self.open_gcode_action)
        self.import_project_action = QAction("Import Project…", self)
        self.import_project_action.triggered.connect(self.events.import_project_requested)
        file_menu.addAction(self.import_project_action)
        file_menu.addSeparator()
        settings_action = QAction("Settings…", self)
        settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        settings_action.setShortcut(QKeySequence.StandardKey.Preferences)
        settings_action.triggered.connect(self.events.show_settings_requested)
        file_menu.addAction(settings_action)
        quit_action = QAction("Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        self.edit_menu = self.menuBar().addMenu("Edit")
        self.edit_actions: list[QAction] = []
        edit_items = [
            ("Undo", QKeySequence.StandardKey.Undo, self.editor.edit_undo),
            ("Redo", QKeySequence.StandardKey.Redo, self.editor.edit_redo),
            None,
            ("Cut", QKeySequence.StandardKey.Cut, self.editor.edit_cut),
            ("Copy", QKeySequence.StandardKey.Copy, self.editor.edit_copy),
            ("Paste", QKeySequence.StandardKey.Paste, self.editor.edit_paste),
            ("Delete", None, self.editor.edit_delete),
            None,
            ("Select All", QKeySequence.StandardKey.SelectAll, self.editor.edit_select_all),
        ]
        for entry in edit_items:
            if entry is None:
                self.edit_menu.addSeparator()
                continue
            label, shortcut, slot = entry
            action = QAction(label, self)
            if shortcut is not None:
                action.setShortcut(shortcut)
            action.triggered.connect(slot)
            self.edit_menu.addAction(action)
            self.edit_actions.append(action)

        self.undo_action, self.redo_action = self.edit_actions[0], self.edit_actions[1]
        self.editor.history_changed.connect(self._update_edit_actions)
        QApplication.instance().focusChanged.connect(lambda *_: self._update_edit_actions())

        self.playground_menu = self.menuBar().addMenu("Playground")
        self.save_project_action = QAction("Save", self)
        self.save_project_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_project_action.triggered.connect(self.events.save_project_requested)
        self.playground_menu.addAction(self.save_project_action)
        self.save_project_as_action = QAction("Save As…", self)
        self.save_project_as_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.save_project_as_action.triggered.connect(self.events.save_project_as_requested)
        self.playground_menu.addAction(self.save_project_as_action)
        self.playground_menu.addSeparator()
        self.save_gcode_action = QAction("Download G-code…", self)
        self.save_gcode_action.triggered.connect(self.events.save_gcode_requested)
        self.playground_menu.addAction(self.save_gcode_action)
        self.export_project_action = QAction("Export Project…", self)
        self.export_project_action.triggered.connect(self.events.export_project_requested)
        self.playground_menu.addAction(self.export_project_action)
        self.playground_menu.addSeparator()
        preview_menu = self.playground_menu.addMenu("Preview")
        preview_menu.addAction("Fit", self.fit_preview)
        preview_menu.addAction("Resize", lambda: self.toggle_selection("resize"))
        preview_menu.addAction("Crop", lambda: self.toggle_selection("crop"))
        preview_menu.addAction("3D", self.depth_button.toggle)

        machine_menu = self.machine_menu = self.menuBar().addMenu("Machine")
        machine_menu.addAction("Refresh Ports", self.populate_ports)
        machine_menu.addAction("Request Settings", lambda: self.send_command("$$"))
        machine_menu.addAction("Request Parser State", lambda: self.send_command("$G"))
        machine_menu.addAction("Soft Reset", self.soft_reset)
        machine_menu.addAction("Sleep Controller", self.sleep_machine)
        machine_menu.addSeparator()
        machine_menu.addAction("Set Home Position", self.set_home_position)
        machine_menu.addAction("Go to Home", self.go_home)
        machine_menu.addAction("Go to Work Zero", self.go_to_work_zero)
        machine_menu.addSeparator()
        self.alarm_action = machine_menu.addAction("Alarms...", self.show_alarms)
        self.alarm_action.setEnabled(False)
        self.pages.currentChanged.connect(self._on_page_changed)
        self._on_page_changed(self.pages.currentIndex())

        window_menu = self.menuBar().addMenu("Window")
        projects_action = QAction("Projects", self)
        projects_action.setShortcut(QKeySequence("Ctrl+1"))
        projects_action.triggered.connect(self.events.show_projects_requested)
        window_menu.addAction(projects_action)
        playground_action = QAction("Playground", self)
        playground_action.setShortcut(QKeySequence("Ctrl+2"))
        playground_action.triggered.connect(self.events.show_playground_requested)
        window_menu.addAction(playground_action)
        editor_action = QAction("Editor", self)
        editor_action.setShortcut(QKeySequence("Ctrl+3"))
        editor_action.triggered.connect(self.events.show_editor_requested)
        window_menu.addAction(editor_action)

        help_menu = self.menuBar().addMenu("Help")
        help_menu.addAction("Laser Safety", self.show_safety)
        help_menu.addAction("About", self.show_about)

    def _style_widgets(self) -> None:
        """Light touches on top of the native macOS look; everything else follows the system palette."""
        self.job_detail_label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self.position_label.setFont(self._mono_font())
        coordinate_palette = self.position_label.palette()
        coordinate_palette.setColor(QPalette.ColorRole.WindowText, self._system_tint("green", self.palette()))
        self.position_label.setPalette(coordinate_palette)

        for button, tint in (
            (self.emergency_button, "red"),
            (self.abort_button, "red"),
            (self.test_button, "orange"),
        ):
            tinted = button.palette()
            tinted.setColor(QPalette.ColorRole.ButtonText, self._system_tint(tint, self.palette()))
            tinted.setColor(
                QPalette.ColorGroup.Disabled,
                QPalette.ColorRole.ButtonText,
                self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText),
            )
            button.setPalette(tinted)

        # Keep at most two prominent (accent-coloured) buttons in the window.
        for button in (self.connect_button, self.generate_button):
            button.setDefault(True)

        for spin in self.findChildren(QAbstractSpinBox):
            spin.setMinimumHeight(30)
        self._apply_field_style()

        # Nothing takes keyboard focus at launch; a control gets focus only when clicked.
        for control in self.findChildren((QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)):
            control.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.status_chip.setMinimumWidth(110)
        install_pointer_cursor(self)
        self._set_status("Disconnected")

    def _apply_field_style(self) -> None:
        """Rounded text and number fields, styled per widget so buttons keep the native shape."""
        background, border = field_colours(self.palette())
        field = f"background: {background}; border: 1px solid {border}; border-radius: 7px; padding: 4px 8px 4px 10px;"
        for edit in self.findChildren(QLineEdit):
            if not isinstance(edit.parent(), QAbstractSpinBox):
                edit.setStyleSheet(f"QLineEdit {{ {field} }} QLineEdit:hover {{ border-color: #8e8e93; }}")
        for spin in self.findChildren(QAbstractSpinBox):
            spin.setStyleSheet(
                f"QAbstractSpinBox {{ {field} padding-right: 24px; }} QAbstractSpinBox:hover {{ border-color: #8e8e93; }}"
                " QLineEdit { border: none; background: transparent; padding: 0px; }"
            )
