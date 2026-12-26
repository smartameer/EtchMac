from __future__ import annotations

from ...depth import DepthModel, depth_map


class DepthPreviewMixin:
    def _depth_model(self) -> DepthModel:
        return DepthModel(
            watts=self.laser_watts.value(),
            spot_mm=self.spot_input.value(),
        )

    def _toggle_depth_view(self, checked: bool) -> None:
        self.preview_view.setVisible(not checked)
        self.horizontal_ruler.setVisible(not checked)
        self.vertical_ruler.setVisible(not checked)
        self.depth_view.setVisible(checked)
        self._refresh_depth_view()

    def _refresh_depth_view(self) -> None:
        view = getattr(self, "depth_view", None)
        if view is None or not self.depth_button.isChecked():
            return
        if self.image_path is None:
            view.show_message("Open artwork to see the depth map")
            return
        if self.operation_mode.currentData() == "cut":
            view.show_message("Cut mode has no depth preview")
            return
        try:
            view.show_depth(
                depth_map(
                    self._generation_source(),
                    self._raster_settings(),
                    self._depth_model(),
                    solid=self._solid_pixels,
                )
            )
        except (OSError, ValueError) as error:
            view.show_message(str(error))
