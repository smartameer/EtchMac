from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal


class AppEvents(QObject):
    """Single hub of application events. Emitters call `.emit()`; the window connects handlers."""

    # User actions
    select_image_requested = pyqtSignal()
    open_gcode_requested = pyqtSignal()
    save_gcode_requested = pyqtSignal()
    generate_gcode_requested = pyqtSignal()
    show_editor_requested = pyqtSignal()
    show_projects_requested = pyqtSignal()
    show_playground_requested = pyqtSignal()
    show_settings_requested = pyqtSignal()
    save_project_requested = pyqtSignal()
    save_project_as_requested = pyqtSignal()
    export_project_requested = pyqtSignal()
    import_project_requested = pyqtSignal()
    open_project_requested = pyqtSignal(object)
    project_deleted = pyqtSignal(object)
    new_playground_requested = pyqtSignal()
    send_to_playground_requested = pyqtSignal(str)
    fit_preview_requested = pyqtSignal()
    toggle_selection_requested = pyqtSignal(str)
    populate_ports_requested = pyqtSignal()
    toggle_connection_requested = pyqtSignal()
    disconnect_requested = pyqtSignal()
    toggle_sleep_requested = pyqtSignal()
    show_alarms_requested = pyqtSignal()
    return_to_zero_requested = pyqtSignal()
    set_work_zero_requested = pyqtSignal()
    send_command_requested = pyqtSignal(str)
    joystick_jog_requested = pyqtSignal(str)
    jog_requested = pyqtSignal(float, float, float)
    frame_job_requested = pyqtSignal()
    start_job_requested = pyqtSignal()
    toggle_pause_requested = pyqtSignal()
    abort_job_requested = pyqtSignal()
    start_laser_test_requested = pyqtSignal()
    stop_laser_test_requested = pyqtSignal()
    air_assist_toggled = pyqtSignal(bool)
    air_output_changed = pyqtSignal(int)
    passes_changed = pyqtSignal(int)
    width_changed = pyqtSignal(float)
    height_changed = pyqtSignal(float)
    aspect_lock_toggled = pyqtSignal(bool)
    depth_view_toggled = pyqtSignal(bool)
    refresh_depth_view_requested = pyqtSignal()

    # Machine events
    status_changed = pyqtSignal(object)  # payload: GrblStatus
    machine_state_changed = pyqtSignal(str)  # state label shown in the status chip

    # Console
    log_requested = pyqtSignal(str, str, str)  # prefix, message, colour
