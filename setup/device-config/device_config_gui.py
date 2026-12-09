"""
A window that sets up a new client's device to what they bought, from the project's
full config.

It covers what the client contracted and what the app cannot change by itself; everything
else keeps the value of the base config and is configured later, in the plant, from the
app:

  - Device: the client, the project and device ids, and the language. The app's name and
    description belong to the product and are shown, not edited.
  - Cameras: add and delete cameras, and give each its name, brand, address and decode
    size. The app edits a camera but cannot add or delete one, and shows the decode size
    without editing it: every pixel value of the config —the pipelines' regions, the
    heights and zones of `process:`— is measured in that size, so it is chosen here,
    before anything is drawn. 0 x 0 is the size of the video. A new camera takes the next
    free `camera_<N>` and starts as a copy of the base's first camera with its name,
    address and lens calibration blank (`device_config.new_camera_section()`).
  - Models: which models of the base the device carries. A pipeline that runs an excluded
    model is removed with it; which pipeline runs which model is code, and is read from
    `pipeline_factory.get_model_slots()`.
  - Preview: the config that would be written, and what the edit left to look at.

Pipelines are not edited here. A deleted camera leaves every pipeline that saw it, and a
pipeline left without cameras is kept disabled; a new camera is seen by no pipeline. Both
are assigned later in the app's inference tab (`device_config.edit_device_config()`).

It looks like the app because it is built from the app's own pieces: the theme of
`ui/theme.py` —dark or light as the base's `ui.dark_mode` says— and the field builders of
`ui/widgets/form.py`, which also keep a value the choices do not have instead of losing
it on save. The texts are not in `ui/strings.py`: this is an internal tool, in English
like the rest of `setup/`.

Nothing is written until Save. The file goes to the output folder —`out/` next to this
script by default, which is not versioned— named after the client, the device and the
moment it was created (`device_config.output_file_name()`), so files from different
devices and different days sit side by side. It is copied by hand to the device's build
as `installation/config.yaml`.

The base config can be any config.yaml, including one written here: open it to start a
new device from it.

    .venv/bin/python setup/device-config/device_config_gui.py [--base PATH] [--output-dir DIR]
"""

import argparse
import copy
import os
import sys
from datetime import datetime

import yaml
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from device_config import (
    DEFAULT_BASE_PATH,
    DEFAULT_OUTPUT_DIR,
    DeviceConfig,
    edit_device_config,
    get_camera_sections,
    get_pipeline_sections,
    get_value,
    load_config,
    new_camera_section,
    next_camera_slot,
    output_file_name,
    save_config,
    set_value,
    unique_path,
)

# The camera catalog, the pipeline registry and the look live in the app; this script runs
# from the repo.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from system.inference.pipeline_factory import get_model_slots           # noqa: E402
from tools.camera.camera_catalog import CAMERA_CATALOG                  # noqa: E402
from ui import theme                                                    # noqa: E402
from ui.widgets.form import (                                           # noqa: E402
    add_form_row,
    add_hint_row,
    build_combo_box,
    build_group_box,
    build_line_edit,
    build_readonly_line_edit,
    build_spin_box,
    build_value_combo_box,
    install_wheel_guard,
    wrap_in_card,
)

# (label, dotted key, choices or None). A key missing in the base is not shown.
DEVICE_FIELDS = [
    ("Client", "project.client", None),
    ("Project id", "project.project_id", None),
    ("Device id", "system.device_id", None),
    ("Language", "ui.language", ("es", "en", "pt")),
]

# Shown read-only: they belong to the product, not to the client.
FIXED_FIELDS = [("App name", "system.app_name"), ("App description", "system.app_description")]

CAMERA_COLUMNS = ("Slot", "Name", "Brand", "Address", "Decode width", "Decode height", "")

# What `address` holds for each driver, as the placeholder of an empty address.
_ADDRESS_HINTS = {
    "rtsp": "rtsp://<ip>:<port>/<path>",
    "video_file": "recordings/<file>.mp4",
    "basler_gige": "IP or serial number",
    "st_gige": "IP or serial number",
}

_MAX_SIZE_PX = 8192
_INT_LIMIT = 2**31 - 1
_PAGE_MARGIN_PX = 16
_CELL_PADDING_PX = 16
_GRID_COLUMN_GAP_PX = 24

# Object names and properties the app's stylesheet paints (`ui/styles/app.qss`).
_STATUS_OBJECT_NAME = "statusPill"
_HINT_OBJECT_NAME = "hintLabel"
_PRIMARY_BUTTON_OBJECT_NAME = "primaryButton"
_DELETE_BUTTON_OBJECT_NAME = "clearButton"
_CARD_TABLE_OBJECT_NAME = "cardTable"
_STATE_OK = "ok"
_STATE_ERROR = "error"
_STATE_NEUTRAL = "neutral"


class _CameraRow:
    """One camera of the table: its slot, the section it starts from and its editors."""

    def __init__(self, slot: str, section: dict):
        self.slot = slot
        self._section = section

        self.name_edit = build_line_edit(section.get("name", ""))
        brands = {str(entry.get("label", brand)): brand
                  for brand, entry in CAMERA_CATALOG.items()}
        self.brand_combo = build_value_combo_box(brands, section.get("brand", ""))
        self.address_edit = build_line_edit(section.get("address", ""))

        decode = section.get("decode") or {}
        self.width_spin = _build_size_spin(decode.get("width_px", 0))
        self.height_spin = _build_size_spin(decode.get("height_px", 0))
        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName(_DELETE_BUTTON_OBJECT_NAME)

        self.brand_combo.currentIndexChanged.connect(self._on_brand_changed)
        self._on_brand_changed()

    @property
    def decodes(self) -> bool:
        """Whether the chosen brand decodes video, and so reads the `decode` size."""
        return bool(CAMERA_CATALOG.get(self.brand_combo.currentData(), {}).get("decodes"))

    def to_section(self) -> dict:
        """The camera's section with the edits applied; raises ValueError for a half size."""
        section = copy.deepcopy(self._section)
        section["name"] = self.name_edit.text().strip()
        section["address"] = self.address_edit.text().strip()

        brand = self.brand_combo.currentData()
        entry = CAMERA_CATALOG.get(brand)
        if entry is not None and brand != section.get("brand"):
            section["brand"] = brand
            section["driver"] = entry["driver"]
            models = entry.get("models") or []
            if section.get("model") not in models:
                section["model"] = models[0] if models else ""

        if self.decodes:
            width_px, height_px = self.width_spin.value(), self.height_spin.value()
            if bool(width_px) != bool(height_px):
                raise ValueError(f"{self.slot}: the decode width and height go together; "
                                 f"0 x 0 is the size of the video.")
            if not isinstance(section.get("decode"), dict):
                section["decode"] = {"backend": "cpu"}
            section["decode"].update(width_px=width_px, height_px=height_px)
        return section

    def _on_brand_changed(self):
        decodes = self.decodes
        self.width_spin.setEnabled(decodes)
        self.height_spin.setEnabled(decodes)
        driver = CAMERA_CATALOG.get(self.brand_combo.currentData(), {}).get("driver", "")
        self.address_edit.setPlaceholderText(_ADDRESS_HINTS.get(driver, ""))


class DeviceConfigWindow(QMainWindow):
    """The base config, the four tabs, and the output folder with Save."""

    def __init__(self, base_path: str = DEFAULT_BASE_PATH,
                 output_dir: str = DEFAULT_OUTPUT_DIR):
        super().__init__()
        self.setWindowTitle("Device config")
        self.setWindowIcon(theme.get_app_icon())
        self.resize(1180, 760)
        theme.load_fonts()
        install_wheel_guard(QApplication.instance())

        self._base: dict = {}
        # Dotted key -> (widget, value in the base), to give the value back its type.
        self._fields: dict[str, tuple[QWidget, object]] = {}
        self._camera_rows: list[_CameraRow] = []
        self._model_checks: dict[str, QCheckBox] = {}
        self._model_users: dict[str, QLabel] = {}
        # Pipeline slot -> the model slots it runs.
        self._pipeline_models: dict[str, tuple[str, ...]] = {}
        self._pipeline_names: dict[str, str] = {}

        self._base_edit = build_readonly_line_edit(base_path)
        open_button = QPushButton("Open…")
        open_button.clicked.connect(self._on_open_base)
        base_row = QHBoxLayout()
        base_row.addWidget(QLabel("Base config:"))
        base_row.addWidget(self._base_edit, 1)
        base_row.addWidget(open_button)

        self._tabs = QTabWidget()
        self._tabs.currentChanged.connect(self._on_tab_changed)

        self._output_edit = build_line_edit(output_dir)
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._on_browse_output)
        self._save_button = QPushButton("Save")
        self._save_button.setObjectName(_PRIMARY_BUTTON_OBJECT_NAME)
        self._save_button.setDefault(True)
        self._save_button.clicked.connect(self.save)
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel("Output folder:"))
        output_row.addWidget(self._output_edit, 1)
        output_row.addWidget(browse_button)
        output_row.addWidget(self._save_button)

        self._status = QLabel()
        self._status.setObjectName(_STATUS_OBJECT_NAME)
        self._status.setWordWrap(True)
        self._status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout = QVBoxLayout()
        layout.setContentsMargins(*(_PAGE_MARGIN_PX,) * 4)
        layout.addLayout(base_row)
        layout.addWidget(self._tabs, 1)
        layout.addLayout(output_row)
        layout.addWidget(self._status)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.load_base(base_path)

    def load_base(self, path: str):
        """Reads the base config and rebuilds every tab from it."""
        try:
            base = load_config(path)
        except (OSError, yaml.YAMLError) as error:
            self._show_status(f"Could not read {path}: {error}", _STATE_ERROR)
            return
        self._base = base
        self._base_edit.setText(path)
        self.setStyleSheet(theme.load_stylesheet(bool(get_value(base, "ui.dark_mode", True))))
        self._fields.clear()
        self._camera_rows.clear()
        self._model_checks.clear()
        self._model_users.clear()
        pipelines = get_pipeline_sections(base)
        self._pipeline_models = {slot: get_model_slots(section.get("type"))
                                 for slot, section in pipelines.items()}
        self._pipeline_names = {slot: str(section.get("name", "") or "")
                                for slot, section in pipelines.items()}

        # The preview tab does not exist until the end: no tab change is handled meanwhile.
        self._tabs.blockSignals(True)
        while self._tabs.count():
            page = self._tabs.widget(0)
            self._tabs.removeTab(0)
            page.deleteLater()

        self._tabs.addTab(wrap_in_card(self._build_device_tab(), scroll=True), "Device")
        self._tabs.addTab(wrap_in_card(self._build_cameras_tab(), center=False), "Cameras")
        self._tabs.addTab(wrap_in_card(self._build_models_tab(), scroll=True), "Models")
        self._preview = QPlainTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._preview.setFont(QFont(theme.FONT_MONO))
        self._tabs.addTab(self._preview, "Preview")
        self._tabs.blockSignals(False)
        self._on_cameras_changed()
        self._on_models_changed()
        self._show_status(f"Loaded {path}.", _STATE_NEUTRAL)

    def add_camera(self) -> str:
        """Adds a camera at the next free slot, shaped like the base's first one; returns the slot."""
        base_cameras = get_camera_sections(self._base)
        slot = next_camera_slot(list(base_cameras) + [row.slot for row in self._camera_rows])
        template = next(iter(base_cameras.values()), None)
        self._append_camera_row(slot, new_camera_section(template))
        self._on_cameras_changed()
        return slot

    def delete_camera(self, slot: str):
        """Removes the camera's row; the base keeps it, so reopening the base brings it back."""
        index = [row.slot for row in self._camera_rows].index(slot)
        self._camera_table.removeRow(index)
        del self._camera_rows[index]
        self._on_cameras_changed()

    def build(self) -> DeviceConfig:
        """
        The device's config from what the tabs say, without writing anything.

        Raises ValueError with a message for the person: no camera, no device id, or a
        decode size with only one side.
        """
        if not self._base:
            raise ValueError("No base config loaded.")
        cameras = {row.slot: row.to_section() for row in self._camera_rows}
        models = [slot for slot, check in self._model_checks.items() if check.isChecked()]
        device = edit_device_config(self._base, cameras=cameras, models=models,
                                    pipeline_models=self._pipeline_models)

        for key, (widget, original) in self._fields.items():
            set_value(device.config, key, _read_field(widget, original))
        if "system.device_id" in self._fields and not str(
                get_value(device.config, "system.device_id", "") or "").strip():
            raise ValueError("The device id is empty.")
        return device

    def save(self) -> str | None:
        """Builds the config and writes it to the output folder; returns the path or None."""
        try:
            device = self.build()
        except ValueError as error:
            self._show_status(str(error), _STATE_ERROR)
            return None

        output_dir = self._output_edit.text().strip() or DEFAULT_OUTPUT_DIR
        path = unique_path(os.path.join(output_dir,
                                        output_file_name(device.config, datetime.now())))
        try:
            save_config(device.config, path)
        except OSError as error:
            self._show_status(f"Could not write {path}: {error}", _STATE_ERROR)
            return None
        self._show_status(f"Written: {path}\nCopy it to the device's build as "
                          f"installation/config.yaml.", _STATE_OK)
        return path

    def render_preview(self) -> str:
        """The notes and the YAML that Save would write, or the reason it would not."""
        try:
            device = self.build()
        except ValueError as error:
            return f"# Cannot build the config: {error}\n"

        notes = [f"# Pipeline '{slot}' removed: it runs an excluded model."
                 for slot in device.dropped_pipelines]
        notes += [f"# Pipeline '{slot}' disabled: none of its cameras is left. Assign them "
                  f"in the app's inference tab." for slot in device.disabled_pipelines]
        notes += [f"# Camera '{slot}' runs no pipeline yet. Assign it in the app's "
                  f"inference tab." for slot in device.idle_cameras]
        notes += [f"# WARN: '{path}' is now an empty list, which may mean 'all'. Check it."
                  for path in device.emptied_lists]
        body = yaml.safe_dump(device.config, default_flow_style=False, sort_keys=False,
                              allow_unicode=True)
        return "\n".join(notes) + ("\n\n" if notes else "") + body

    @property
    def status_text(self) -> str:
        return self._status.text()

    def _build_device_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        group, form = build_group_box("Client and device")
        missing = object()
        for label, key, choices in DEVICE_FIELDS:
            value = get_value(self._base, key, missing)
            if value is missing:
                continue
            widget = add_form_row(form, label, _build_field(value, choices))
            self._fields[key] = (widget, value)
        add_hint_row(form, "Everything else keeps the value of the base config and is "
                           "configured in the plant, from the app.")
        layout.addWidget(group)

        group, form = build_group_box("Product (fixed)")
        for label, key in FIXED_FIELDS:
            value = get_value(self._base, key)
            if value is not None:
                add_form_row(form, label, build_readonly_line_edit(value))
        if form.rowCount():
            layout.addWidget(group)
        else:
            group.deleteLater()
        layout.addStretch(1)
        return page

    def _build_cameras_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        top_row = QHBoxLayout()
        self._camera_count = QLabel()
        add_button = QPushButton("Add camera")
        add_button.clicked.connect(self.add_camera)
        top_row.addWidget(self._camera_count, 1)
        top_row.addWidget(add_button)
        layout.addLayout(top_row)
        layout.addWidget(_build_hint(
            "Decode size: the frame the whole app works in for a camera that decodes video "
            "(RTSP, recorded video); 0 x 0 is the size of the video. Every pixel value of "
            "the config is measured in it, so choose it before drawing regions. Each "
            "pipeline's region is cut from the full video at its model's input size, "
            "automatically."))

        self._camera_table = QTableWidget(0, len(CAMERA_COLUMNS))
        self._camera_table.setObjectName(_CARD_TABLE_OBJECT_NAME)
        self._camera_table.setHorizontalHeaderLabels(CAMERA_COLUMNS)
        self._camera_table.verticalHeader().setVisible(False)
        self._camera_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self._camera_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(CAMERA_COLUMNS.index("Address"),
                                    QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._camera_table, 1)

        for slot, section in get_camera_sections(self._base).items():
            self._append_camera_row(slot, section)
        return page

    def _build_models_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        group, form = build_group_box("Models this device carries")
        models = (self._base.get("inference", {}) or {}).get("models", {}) or {}
        if models:
            grid_widget = QWidget()
            grid = QGridLayout(grid_widget)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(_GRID_COLUMN_GAP_PX)
            for column, title in enumerate(("Model", "Type", "Weights", "Used by")):
                grid.addWidget(_build_bold_label(title), 0, column)
            for row, (model_slot, section) in enumerate(models.items(), start=1):
                section = section or {}
                check = QCheckBox(model_slot)
                check.setChecked(True)
                check.toggled.connect(self._on_models_changed)
                self._model_checks[model_slot] = check
                users = _build_hint("")
                self._model_users[model_slot] = users
                grid.addWidget(check, row, 0)
                grid.addWidget(QLabel(str(section.get("type", ""))), row, 1)
                grid.addWidget(QLabel(str(section.get("path", ""))), row, 2)
                grid.addWidget(users, row, 3)
            grid.setColumnStretch(3, 1)
            form.addRow(grid_widget)
            add_hint_row(form, "A pipeline that runs an excluded model is removed with it.")
        else:
            add_hint_row(form, "The base config declares no models.")
        layout.addWidget(group)
        layout.addStretch(1)
        return page

    def _append_camera_row(self, slot: str, section: dict):
        row = _CameraRow(slot, section)
        index = self._camera_table.rowCount()
        self._camera_table.insertRow(index)
        slot_item = QTableWidgetItem(slot)
        slot_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self._camera_table.setItem(index, 0, slot_item)
        for column, widget in enumerate((row.name_edit, row.brand_combo, row.address_edit,
                                         row.width_spin, row.height_spin, row.delete_button),
                                        start=1):
            self._camera_table.setCellWidget(index, column, widget)
        row.delete_button.clicked.connect(lambda: self.delete_camera(slot))
        self._camera_rows.append(row)
        self._fit_camera_columns()

    def _fit_camera_columns(self):
        """
        Widens each column to its header, its text and the widgets in its cells: Qt sizes a
        column by the first two only. Runs again when the window shows, because the
        header's size depends on the stylesheet, which applies only then.
        """
        header = self._camera_table.horizontalHeader()
        for column in range(self._camera_table.columnCount()):
            if header.sectionResizeMode(column) == QHeaderView.ResizeMode.Stretch:
                continue
            widths = [header.sectionSizeHint(column),
                      self._camera_table.sizeHintForColumn(column)]
            for index in range(self._camera_table.rowCount()):
                widget = self._camera_table.cellWidget(index, column)
                if widget is not None:
                    widths.append(widget.sizeHint().width() + _CELL_PADDING_PX)
            header.resizeSection(column, max(widths))

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_camera_columns()

    def _on_cameras_changed(self):
        count = len(self._camera_rows)
        self._camera_count.setText(f"{count} camera(s) on this device.")

    def _on_models_changed(self):
        for model_slot, label in self._model_users.items():
            users = [slot for slot, model_slots in self._pipeline_models.items()
                     if model_slot in model_slots]
            names = ", ".join(f"{slot} ({self._pipeline_names[slot]})"
                              if self._pipeline_names.get(slot) else slot for slot in users)
            is_removing = not self._model_checks[model_slot].isChecked() and bool(users)
            label.setText(f"removes {names}" if is_removing else names or "no pipeline")
            _set_style_property(label, "warn", is_removing)

    def _on_tab_changed(self, index: int):
        if self._tabs.widget(index) is self._preview:
            self._preview.setPlainText(self.render_preview())

    def _on_open_base(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "Base config", os.path.dirname(self._base_edit.text()),
            "YAML (*.yaml *.yml);;All files (*)")
        if path:
            self.load_base(path)

    def _on_browse_output(self):
        path = QFileDialog.getExistingDirectory(self, "Output folder",
                                                self._output_edit.text())
        if path:
            self._output_edit.setText(path)

    def _show_status(self, text: str, state: str):
        self._status.setText(text)
        _set_style_property(self._status, "state", state)


def _build_field(value: object, choices: tuple[str, ...] | None) -> QWidget:
    """The editor for a config value, chosen by its type in the base."""
    if choices is not None:
        # A value outside the choices is kept as one, instead of lost on save.
        return build_combo_box(list(choices), value)
    if isinstance(value, int) and not isinstance(value, bool):
        return build_spin_box(-_INT_LIMIT, _INT_LIMIT, value)
    return build_line_edit("" if value is None else str(value))


def _read_field(widget: QWidget, original: object) -> object:
    """The widget's value, with the type of the base value."""
    if isinstance(widget, QComboBox):
        return widget.currentText()
    if isinstance(widget, QSpinBox):
        return widget.value()
    text = widget.text().strip() if isinstance(widget, QLineEdit) else ""
    return None if original is None and not text else text


def _build_size_spin(value: object) -> QSpinBox:
    spin = build_spin_box(0, _MAX_SIZE_PX, int(value or 0))
    spin.setSuffix(" px")
    return spin


def _build_hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(_HINT_OBJECT_NAME)
    label.setWordWrap(True)
    return label


def _build_bold_label(text: str) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _set_style_property(widget: QWidget, name: str, value: object):
    """Sets a property the stylesheet reads, and repaints: Qt does not re-apply it alone."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Set up a new client's device config.yaml from the project's full "
                    "config, in a window.")
    parser.add_argument("--base", default=DEFAULT_BASE_PATH,
                        help="config to start from (default: the repo's config.yaml)")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR,
                        help="where Save writes (default: out/ next to this script)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    window = DeviceConfigWindow(args.base, args.output_dir)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
