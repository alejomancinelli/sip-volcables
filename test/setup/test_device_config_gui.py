"""
Tests de la ventana que arma el config de un equipo: qué campos muestra, cómo se agregan y
se borran cámaras, qué modelos lleva y cómo se nombra y se escribe el archivo.

Construye widgets, así que usa un `QApplication` sin pantalla —plataforma `offscreen`—.
`setup/` no es un paquete importable: `device_config` se registra en `sys.modules` antes
de cargar la ventana, que lo importa por nombre como cuando se corre desde su carpeta. Qué
modelos corre cada pipeline sale de la fábrica de pipelines del proyecto, así que la base
usa los `type` que registra.
"""

import importlib.util
import os
import sys

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent                                       # noqa: E402
from PySide6.QtWidgets import QApplication, QStyleFactory               # noqa: E402

from system.inference.pipeline_factory import REGISTERED_PIPELINES     # noqa: E402

_SCRIPT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.pardir,
    "setup", "device-config")


@pytest.fixture(scope="module", autouse=True)
def qt_app():
    """Un QApplication para todo el módulo: Qt no admite dos en el mismo proceso."""
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _restore_app_style(qt_app):
    """
    La ventana instala el estilo con el guardia de la rueda en la aplicación, que comparte
    toda la suite: se devuelve el de antes, como en `test_main_window.py`, para que el
    control sin guardia de `test_form.py` no dependa del orden.
    """
    original_style = qt_app.style().name()
    yield
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    qt_app.setStyle(QStyleFactory.create(original_style))


def _load(monkeypatch, name: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_SCRIPT_DIR, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    # Los dataclass buscan su módulo en sys.modules mientras se arman.
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def gui(monkeypatch):
    _load(monkeypatch, "device_config")
    return _load(monkeypatch, "device_config_gui")


def _camera(slot: str, brand: str = "rtsp", driver: str = "rtsp") -> dict:
    return {"name": slot.upper(), "enabled": True, "brand": brand, "model": "generic",
            "driver": driver, "address": f"rtsp://10.0.0.1/{slot}",
            "decode": {"backend": "auto", "width_px": 640, "height_px": 360},
            "lens_health": {"reference": {"variance": 9.5, "sample_count": 30}}}


def _base() -> dict:
    return {
        "project": {"client": "Cargill APS", "project_id": 12345},
        "system": {"app_name": "SIVA", "app_description": "Autodescarga",
                   "device_id": "DEVICE_ID"},
        "ui": {"language": "es"},
        "modbus": {"slave_id": 1, "tcp": {"enabled": True, "port": 502}},
        "process": {"stopper_check": {"raised_y_px": {"camera_1": 725, "camera_2": 685}}},
        "inference": {
            "pipelines": {
                "pipeline_1": {"name": "Grano", "type": "grain_flow",
                               "cameras": ["camera_3", "camera_4"]},
                "pipeline_2": {"name": "Personas", "type": "person_safety",
                               "cameras": ["camera_3", "camera_4"]},
                "pipeline_3": {"name": "Calzas", "type": "stopper_check",
                               "cameras": ["camera_1", "camera_2"]},
            },
            "models": {"grain_cls": {"type": "yolo_cls"}, "person_det": {"type": "yolo_det"},
                       "stopper_seg": {"type": "yolo_seg"}},
        },
        "cameras": {slot: _camera(slot)
                    for slot in ("camera_1", "camera_2", "camera_3", "camera_4")},
    }


def _write_base(tmp_path, base: dict) -> str:
    base_path = tmp_path / "config.yaml"
    base_path.write_text(yaml.safe_dump(base, sort_keys=False), encoding="utf-8")
    return str(base_path)


@pytest.fixture
def window(gui, tmp_path):
    window = gui.DeviceConfigWindow(_write_base(tmp_path, _base()), str(tmp_path / "out"))
    yield window
    window.deleteLater()


def _row(window, slot: str):
    return next(row for row in window._camera_rows if row.slot == slot)


def test_the_base_uses_pipeline_types_the_project_registers():
    """Si un fork renombra los tipos, este archivo se entera acá y no en un test confuso."""
    assert {"grain_flow", "person_safety", "stopper_check"} <= set(REGISTERED_PIPELINES)


class TestLook:
    def test_it_wears_the_app_theme_the_base_chooses(self, gui, window, tmp_path):
        """Sin `ui.dark_mode` abre oscura, como la app; con `false`, clara."""
        base = _base()
        base["ui"]["dark_mode"] = False
        light = gui.DeviceConfigWindow(_write_base(tmp_path, base), str(tmp_path))
        assert window.styleSheet() and light.styleSheet()
        assert window.styleSheet() != light.styleSheet()

    def test_an_excluded_model_is_painted_as_a_warning(self, window):
        window._model_checks["person_det"].setChecked(False)
        assert window._model_users["person_det"].property("warn") is True
        assert window._model_users["grain_cls"].property("warn") is False


class TestFields:
    def test_only_the_client_and_device_fields_are_editable(self, window):
        assert sorted(window._fields) == ["project.client", "project.project_id",
                                          "system.device_id", "ui.language"]

    def test_the_app_name_and_subsystems_keep_the_base_values(self, window):
        config = window.build().config
        assert config["system"]["app_name"] == "SIVA"
        assert config["modbus"] == {"slave_id": 1, "tcp": {"enabled": True, "port": 502}}

    def test_each_value_comes_back_with_the_type_it_had(self, window):
        window._fields["project.project_id"][0].setValue(777)
        window._fields["system.device_id"][0].setText("  VOLC-02 ")
        config = window.build().config
        assert config["project"]["project_id"] == 777
        assert config["system"]["device_id"] == "VOLC-02"

    def test_a_language_outside_the_choices_is_kept(self, gui, tmp_path):
        base = _base()
        base["ui"]["language"] = "fr"
        window = gui.DeviceConfigWindow(_write_base(tmp_path, base), str(tmp_path))
        assert window.build().config["ui"]["language"] == "fr"

    def test_an_empty_device_id_is_rejected(self, window):
        window._fields["system.device_id"][0].setText("")
        with pytest.raises(ValueError, match="device id"):
            window.build()


class TestCameras:
    def test_a_new_camera_takes_the_next_slot_and_starts_blank(self, window):
        assert window.add_camera() == "camera_5"
        camera = window.build().config["cameras"]["camera_5"]
        assert (camera["name"], camera["address"]) == ("", "")
        assert camera["lens_health"]["reference"] == {"variance": 0.0, "sample_count": 0}
        assert camera["decode"]["width_px"] == 640

    def test_a_deleted_camera_leaves_the_config_and_its_pipelines(self, window):
        window.delete_camera("camera_1")
        config = window.build().config
        assert list(config["cameras"]) == ["camera_2", "camera_3", "camera_4"]
        assert config["inference"]["pipelines"]["pipeline_3"]["cameras"] == ["camera_2"]
        assert "camera_1" not in config["process"]["stopper_check"]["raised_y_px"]
        assert window._camera_table.rowCount() == 3

    def test_a_deleted_base_slot_is_not_reused(self, window):
        window.delete_camera("camera_4")
        assert window.add_camera() == "camera_5"

    def test_the_name_brand_address_and_decode_size_are_written(self, window):
        row = _row(window, "camera_3")
        row.name_edit.setText("Acoplado")
        row.address_edit.setText(" rtsp://10.8.51.1/cam_3 ")
        row.width_spin.setValue(1280)
        row.height_spin.setValue(720)
        camera = window.build().config["cameras"]["camera_3"]
        assert (camera["name"], camera["address"]) == ("Acoplado", "rtsp://10.8.51.1/cam_3")
        assert camera["decode"] == {"backend": "auto", "width_px": 1280, "height_px": 720}

    def test_a_new_brand_brings_its_driver_and_model(self, window):
        row = _row(window, "camera_1")
        row.brand_combo.setCurrentIndex(row.brand_combo.findData("basler"))
        camera = window.build().config["cameras"]["camera_1"]
        assert (camera["brand"], camera["driver"]) == ("basler", "basler_gige")
        assert camera["model"] != "generic"
        assert not row.width_spin.isEnabled()

    def test_a_decode_size_with_one_side_is_rejected(self, window):
        _row(window, "camera_2").height_spin.setValue(0)
        with pytest.raises(ValueError, match="camera_2"):
            window.build()

    def test_no_camera_is_rejected(self, window):
        for slot in ["camera_1", "camera_2", "camera_3", "camera_4"]:
            window.delete_camera(slot)
        with pytest.raises(ValueError, match="no cameras"):
            window.build()


class TestModels:
    def test_every_model_starts_included_and_says_who_uses_it(self, window):
        assert all(check.isChecked() for check in window._model_checks.values())
        assert window._model_users["person_det"].text() == "pipeline_2 (Personas)"

    def test_an_excluded_model_takes_its_pipeline_with_it(self, window):
        window._model_checks["person_det"].setChecked(False)
        assert window._model_users["person_det"].text() == "removes pipeline_2 (Personas)"
        config = window.build().config
        assert list(config["inference"]["models"]) == ["grain_cls", "stopper_seg"]
        assert list(config["inference"]["pipelines"]) == ["pipeline_1", "pipeline_3"]


class TestSave:
    def test_the_file_is_named_after_the_client_and_device_in_the_output_folder(
            self, window, tmp_path):
        window._fields["system.device_id"][0].setText("VOLC-02")
        path = window.save()
        assert os.path.dirname(path) == str(tmp_path / "out")
        assert os.path.basename(path).startswith("cargill-aps_volc-02_")
        with open(path, encoding="utf-8") as handle:
            assert yaml.safe_load(handle)["system"]["device_id"] == "VOLC-02"

    def test_saving_twice_keeps_both_files(self, window):
        first, second = window.save(), window.save()
        assert first != second
        assert os.path.exists(first) and os.path.exists(second)

    def test_an_invalid_config_writes_nothing_and_says_why(self, window, tmp_path):
        window._fields["system.device_id"][0].setText("")
        assert window.save() is None
        assert "device id" in window.status_text
        assert not (tmp_path / "out").exists()

    def test_the_preview_says_what_is_left_to_assign_in_the_app(self, window):
        window.delete_camera("camera_1")
        window.delete_camera("camera_2")
        window.add_camera()
        preview = window.render_preview()
        assert "Pipeline 'pipeline_3' disabled" in preview
        assert "Camera 'camera_5' runs no pipeline yet" in preview
