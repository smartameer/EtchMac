from __future__ import annotations

import json
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QComboBox, QDialog, QFileDialog, QInputDialog, QMessageBox

DEFAULT_PROJECT_ROOT = Path.home() / "Library" / "Application Support" / "EtchMac" / "Projects"

PROJECTS_LOCATION_KEY = "projectsLocation"


def project_root() -> Path:
    custom = QSettings("EtchMac", "EtchMac macOS").value(PROJECTS_LOCATION_KEY, "", type=str)
    return Path(custom).expanduser() if custom else DEFAULT_PROJECT_ROOT


PROJECT_FILE = "project.json"


def format_saved_at(saved_at: str) -> str:
    try:
        return datetime.fromisoformat(saved_at).strftime("%d %b %Y, %H:%M")
    except ValueError:
        return saved_at


class ProjectsMixin:
    project_folder: Path | None = None
    project_name = ""
    project_saved_at = ""

    def save_project(self) -> None:
        if self.project_folder is None:
            self.save_project_as()
            return
        self._write_project(self.project_folder, self.project_name)

    def save_project_as(self) -> None:
        if not self.gcode_editor.toPlainText().strip():
            return
        base = self.project_name or (self.image_path.stem if self.image_path else "Project")
        base = re.sub(r" - \d+$", "", base)
        name = self._ask_project_name(self._next_copy_name(base))
        if name is None:
            return
        folder_name = re.sub(r"[^\w\- ]+", "_", name).strip()
        if not folder_name:
            return
        folder = project_root() / folder_name
        if (
            folder.exists()
            and QMessageBox.question(self, "Save Project", f"Replace the existing project '{name}'?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._write_project(folder, name)

    def _ask_project_name(self, default: str) -> str | None:
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Save Project")
        dialog.setLabelText("Project name:")
        dialog.setTextValue(default)
        dialog.setMinimumSize(360, 240)
        dialog.resize(360, 240)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.textValue().strip() or None

    @staticmethod
    def _next_copy_name(base: str) -> str:
        pattern = re.compile(rf"^{re.escape(base)} - (\d+)$")
        indexes: list[int] = []
        root = project_root()
        if root.is_dir():
            for folder in root.iterdir():
                try:
                    existing = json.loads((folder / PROJECT_FILE).read_text(encoding="utf-8")).get("name", "")
                except (OSError, ValueError, AttributeError):
                    continue
                match = pattern.match(str(existing))
                if match:
                    indexes.append(int(match.group(1)))
        return f"{base} - {max(indexes, default=0) + 1}"

    def export_project(self) -> None:
        if not self.gcode_editor.toPlainText().strip():
            return
        base = re.sub(r" - \d+$", "", self.project_name or (self.image_path.stem if self.image_path else "Project"))
        filename, _ = QFileDialog.getSaveFileName(self, "Export Project", f"{base}.zip", "Zip archive (*.zip)")
        if not filename:
            return
        if not filename.lower().endswith(".zip"):
            filename += ".zip"
        project, artwork_bytes = self._build_project(base)
        try:
            with zipfile.ZipFile(filename, "w", zipfile.ZIP_DEFLATED) as archive:
                if artwork_bytes is not None:
                    archive.writestr(project["artwork"], artwork_bytes)
                archive.writestr(PROJECT_FILE, json.dumps(project, indent=2))
        except OSError as error:
            QMessageBox.critical(self, "Export failed", str(error))
            return
        self._log("INFO", f"Exported project {base}", "#8fc7ff")

    def import_project(self) -> None:
        if self.streamer.is_active:
            QMessageBox.information(self, "Import Project", "Finish or abort the active job first.")
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Import Project", "", "Zip archive (*.zip)")
        if not filename:
            return
        try:
            with zipfile.ZipFile(filename) as archive:
                project = json.loads(archive.read(PROJECT_FILE).decode("utf-8"))
                artwork = project.get("artwork")
                if artwork and Path(artwork).name != artwork:
                    raise ValueError("invalid artwork name")
                artwork_bytes = archive.read(artwork) if artwork else None
        except (OSError, KeyError, ValueError, AttributeError, zipfile.BadZipFile) as error:
            QMessageBox.critical(self, "Import failed", f"This is not a valid EtchMac project zip.\n\n{error}")
            return
        name = str(project.get("name") or Path(filename).stem)
        folder_name = re.sub(r"[^\w\- ]+", "_", name).strip() or "Imported"
        folder = project_root() / folder_name
        copy_number = 2
        while folder.exists():
            folder = project_root() / f"{folder_name} {copy_number}"
            copy_number += 1
        try:
            folder.mkdir(parents=True)
            if artwork_bytes is not None:
                (folder / artwork).write_bytes(artwork_bytes)
            (folder / PROJECT_FILE).write_text(json.dumps(project, indent=2), encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "Import failed", str(error))
            return
        self._log("INFO", f"Imported project {name}", "#8fc7ff")
        self._open_project_folder(folder)

    def _build_project(self, name: str) -> tuple[dict, bytes | None]:
        artwork_bytes = self.image_path.read_bytes() if self.image_path and self.image_path.exists() else None
        artwork_name = f"artwork{self.image_path.suffix.lower()}" if artwork_bytes is not None else None
        project = {
            "name": name,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "artwork": artwork_name,
            "artwork_name": self.image_path.name if artwork_bytes is not None else None,
            "crop_fraction": list(self.crop_fraction) if self.crop_fraction else None,
            "operation_mode": self.operation_mode.currentData(),
            "width_mm": self.width_input.value(),
            "height_mm": self.height_input.value(),
            "aspect_lock": self.aspect_lock.isChecked(),
            "resolution": self.resolution_input.value(),
            "threshold": self.threshold_input.value(),
            "power": self.power_slider.value(),
            "feed": self.feed_rate.value(),
            "passes": self.passes_input.value(),
            "path_order": self.path_order.currentData(),
            "air_assist": self.air_toggle.isChecked(),
            "air_output": self.air_output.currentData(),
            "gcode": self.gcode_editor.toPlainText(),
        }
        return project, artwork_bytes

    def _write_project(self, folder: Path, name: str) -> None:
        project, artwork_bytes = self._build_project(name)
        try:
            # The old folder is replaced so no stale artwork is left behind.
            if folder.exists():
                shutil.rmtree(folder)
            folder.mkdir(parents=True)
            if artwork_bytes is not None:
                (folder / project["artwork"]).write_bytes(artwork_bytes)
            (folder / PROJECT_FILE).write_text(json.dumps(project, indent=2), encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "Save failed", str(error))
            return
        self._log("INFO", f"Saved project {name}", "#8fc7ff")
        self.project_folder = folder
        self.project_name = name
        self.project_saved_at = format_saved_at(project["saved_at"])
        self._update_title()
        self._update_controls()

    def _update_title(self) -> None:
        if self.project_folder is None:
            self.setWindowTitle("EtchMac")
            return
        self.setWindowTitle(f"EtchMac - {self.project_name} - {self.project_saved_at}")

    def _forget_deleted_project(self, folder: Path) -> None:
        if folder == self.project_folder:
            self.project_folder = None
            self._update_title()
            self._update_controls()

    def show_projects(self) -> None:
        self.projects_view.reload()
        self.pages.setCurrentWidget(self.projects_view)

    def show_playground(self) -> None:
        self.pages.setCurrentWidget(self.playground)

    def show_editor(self) -> None:
        self.pages.setCurrentWidget(self.editor)
        self.editor.canvas.setFocus()

    def _send_to_playground(self, filename: str) -> None:
        self.load_image_file(Path(filename))
        self.show_playground()

    def _new_playground(self) -> None:
        self._apply_project(project_root(), {})
        if self._start_with_editor:
            self.show_editor()
        else:
            self.show_playground()

    def _open_project_folder(self, folder: Path) -> None:
        if self.streamer.is_active:
            QMessageBox.information(self, "Open Project", "Finish or abort the active job first.")
            return
        try:
            project = json.loads((folder / PROJECT_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Open failed", str(error))
            return
        self._apply_project(folder, project)
        self.show_playground()

    def _apply_project(self, folder: Path, project: dict) -> None:
        self.project_folder = folder if project else None
        self.project_name = project.get("name", folder.name) if project else ""
        self.project_saved_at = format_saved_at(project.get("saved_at", "")) if project else ""
        self._update_title()
        self.image_path = None
        self.artwork_pixmap = None
        self.aspect_ratio = None
        self._exit_selection_mode()
        self.crop_fraction = tuple(project["crop_fraction"]) if project.get("crop_fraction") else None
        artwork = project.get("artwork")
        if artwork and (folder / artwork).exists():
            self.image_path = folder / artwork
            pixmap = QPixmap(str(self.image_path))
            self.artwork_pixmap = None if pixmap.isNull() else pixmap
            self.aspect_ratio = pixmap.width() / pixmap.height() if self.artwork_pixmap else None

        self._set_choice(self.operation_mode, project.get("operation_mode"))
        self.aspect_lock.setChecked(bool(project.get("aspect_lock", True)))
        self._set_silently(self.width_input, float(project.get("width_mm", 50)))
        self._set_silently(self.height_input, float(project.get("height_mm", 50)))
        self.resolution_input.setValue(int(project.get("resolution", 3)))
        self.threshold_input.setValue(int(project.get("threshold", 220)))
        self.power_slider.setValue(int(project.get("power", 500)))
        self.feed_rate.setValue(int(project.get("feed", 1_000)))
        self.passes_input.setValue(int(project.get("passes", 1)))
        self._set_choice(self.path_order, project.get("path_order", "serpentine"))
        self.air_toggle.blockSignals(True)
        self.air_output.blockSignals(True)
        self.air_toggle.setChecked(bool(project.get("air_assist", False)))
        self._set_choice(self.air_output, project.get("air_output"))
        self.air_output.blockSignals(False)
        self.air_toggle.blockSignals(False)

        self.selected_file_label.setText(project.get("artwork_name") or "No artwork selected")
        self.gcode_editor.setPlainText(project.get("gcode", ""))
        self._update_controls()
        self.render_preview()
        if project:
            self._log("INFO", f"Opened project {project.get('name', folder.name)}", "#8fc7ff")

    @staticmethod
    def _set_choice(combo: QComboBox, data: object) -> None:
        index = combo.findData(data)
        if index >= 0:
            combo.setCurrentIndex(index)
