# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from gettext import gettext as _

from gi.repository import Adw, Gdk, Gio, GObject, Gtk

from . import presenter, weight
from .scale.devices import SCALES
from .scale.monitor import ERROR, NO_PERMISSION, READING, SEARCHING

_PAGES = {SEARCHING: "searching", NO_PERMISSION: "permission", ERROR: "error", READING: "reading"}


def _set_class(widget, name, enabled):
    if enabled:
        widget.add_css_class(name)
    else:
        widget.remove_css_class(name)


@Gtk.Template(resource_path="/io/github/CasualClark/HowHeavy/window.ui")
class HowHeavyWindow(Adw.ApplicationWindow):
    __gtype_name__ = "HowHeavyWindow"

    toast_overlay = Gtk.Template.Child()
    split_view = Gtk.Template.Child()
    history_toggle_start = Gtk.Template.Child()
    history_toggle_end = Gtk.Template.Child()
    scale_picker = Gtk.Template.Child()
    window_title = Gtk.Template.Child()
    banner = Gtk.Template.Child()
    page_stack = Gtk.Template.Child()
    error_page = Gtk.Template.Child()
    weight_label = Gtk.Template.Child()
    status_label = Gtk.Template.Child()
    billable_list = Gtk.Template.Child()
    billable_label = Gtk.Template.Child()
    unit_toggles = Gtk.Template.Child()
    history_stack = Gtk.Template.Child()
    history_list = Gtk.Template.Child()

    def __init__(self, *, settings, monitor, store, **kwargs):
        super().__init__(**kwargs)
        self.settings = settings
        self.monitor = monitor
        self.store = store
        self._undo_toast = None
        self._syncing_picker = False
        self._actions = {}

        self._add_actions()
        self._bind_settings()

        self.scale_picker.connect("notify::selected", self._on_picker_changed)
        monitor.scales.connect("items-changed", lambda *_args: self._rebuild_picker())
        monitor.connect("notify::state", lambda *_args: self._on_state_changed())
        monitor.connect("notify::reading", lambda *_args: self._render())
        monitor.connect("notify::selected", lambda *_args: self._on_selected_changed())
        monitor.connect("tare-result", self._on_tare_result)
        settings.connect("changed::display-unit", lambda *_args: self._render())
        settings.connect("changed::billable-rounding", lambda *_args: self._render())

        self._rebuild_picker()
        self._on_state_changed()
        self._on_selected_changed()

    # Setup

    def _add_actions(self):
        for name, callback in (
            ("copy", self._on_copy),
            ("copy-weight", self._on_copy_weight),
            ("copy-billable", self._on_copy_billable),
            ("tare", lambda *_args: self.monitor.request_tare()),
            ("toggle-history", self._on_toggle_history),
            ("supported-scales", self._on_supported_scales),
            ("copy-setup-command", self._on_copy_setup_command),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            self._actions[name] = action
        # Ctrl+C is a bubble-phase window shortcut, not an app accelerator, so a
        # note being edited gets it first and copies its own text.
        shortcuts = Gtk.ShortcutController()
        shortcuts.add_shortcut(Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string("<Control>c"), Gtk.NamedAction.new("win.copy")))
        self.add_controller(shortcuts)

    def _bind_settings(self):
        flags = Gio.SettingsBindFlags.DEFAULT
        self.settings.bind("window-width", self, "default-width", flags)
        self.settings.bind("window-height", self, "default-height", flags)
        self.settings.bind("window-maximized", self, "maximized", flags)
        self.settings.bind("display-unit", self.unit_toggles, "active-name", flags)
        self.settings.bind("history-visible", self.split_view, "show-sidebar", flags)
        for button in (self.history_toggle_start, self.history_toggle_end):
            self.split_view.bind_property(
                "show-sidebar", button, "active",
                GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        self.settings.connect("changed::history-position", lambda *_args: self._apply_history_position())
        self._apply_history_position()

    def _apply_history_position(self):
        at_end = self.settings.get_string("history-position") == "end"
        self.split_view.set_sidebar_position(Gtk.PackType.END if at_end else Gtk.PackType.START)
        self.history_toggle_start.set_visible(not at_end)
        self.history_toggle_end.set_visible(at_end)

    # Scale picker

    def _scale_items(self):
        scales = self.monitor.scales
        return [scales.get_item(i) for i in range(scales.get_n_items())]

    def _rebuild_picker(self):
        items = self._scale_items()
        self._syncing_picker = True
        try:
            self.scale_picker.set_model(Gtk.StringList.new([item.title for item in items]))
            self._sync_picker_selection()
        finally:
            self._syncing_picker = False
        self.scale_picker.set_visible(len(items) >= 2)

    def _sync_picker_selection(self):
        selected = self.monitor.selected
        index = Gtk.INVALID_LIST_POSITION
        for i, item in enumerate(self._scale_items()):
            if selected is not None and item.info.key == selected.info.key:
                index = i
        self.scale_picker.set_selected(index)

    def _on_picker_changed(self, *_args):
        if self._syncing_picker:
            return
        items = self._scale_items()
        index = self.scale_picker.get_selected()
        if index < len(items):
            self.monitor.select(items[index])

    # Monitor state

    def _on_state_changed(self):
        state = self.monitor.state
        if state == ERROR:
            self.error_page.set_description(
                _("{message}\n\nRetrying…").format(message=self.monitor.error_message))
        self.page_stack.set_visible_child_name(_PAGES[state])
        self._render()

    def _on_selected_changed(self):
        selected = self.monitor.selected
        self.window_title.set_subtitle(selected.title if selected else "")
        self._syncing_picker = True
        try:
            self._sync_picker_selection()
        finally:
            self._syncing_picker = False

    def _current_reading(self):
        return self.monitor.reading if self.monitor.state == READING else None

    def _render(self):
        reading = self._current_reading()
        unit = self.settings.get_string("display-unit")
        rounding = self.settings.get_string("billable-rounding")
        view = presenter.present(reading, unit, rounding)

        self.weight_label.set_label(view.weight_text)
        _set_class(self.weight_label, "dimmed", view.weight_dimmed)
        self.status_label.set_label(view.status_text)
        self.status_label.set_visible(bool(view.status_text))
        for style in ("success", "warning"):
            _set_class(self.status_label, style, view.status_style == style)
        self.billable_list.set_visible(view.billable_text is not None)
        self.billable_label.set_label(view.billable_text or "")
        self.banner.set_title(view.banner_text or "")
        self.banner.set_revealed(view.banner_text is not None)
        self.unit_toggles.set_sensitive(view.units_sensitive)

        self._actions["copy"].set_enabled(view.copy_enabled)
        self._actions["copy-weight"].set_enabled(view.copy_enabled)
        self._actions["copy-billable"].set_enabled(
            view.copy_enabled and self._billable_copy_text() is not None)
        self._actions["tare"].set_enabled(self.monitor.state == READING)

    # Copying

    def _weight_copy_text(self):
        reading = self._current_reading()
        if reading is None:
            return None
        return weight.copy_weight_text(
            reading.value, reading.unit_code, self.settings.get_string("display-unit"))

    def _billable_copy_text(self):
        reading = self._current_reading()
        if reading is None:
            return None
        return weight.copy_billable_text(
            reading.value, reading.unit_code,
            self.settings.get_string("display-unit"),
            self.settings.get_string("billable-rounding"))

    def _on_copy(self, *_args):
        text = self._billable_copy_text() or self._weight_copy_text()
        if text:
            self.copy_to_clipboard(text)

    def _on_copy_weight(self, *_args):
        text = self._weight_copy_text()
        if text:
            self.copy_to_clipboard(text)

    def _on_copy_billable(self, *_args):
        text = self._billable_copy_text()
        if text:
            self.copy_to_clipboard(text)

    def copy_to_clipboard(self, text, toast=None):
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(text))
        self.show_toast(toast or _("Copied {text}").format(text=text))

    # Other actions

    def _on_toggle_history(self, *_args):
        self.split_view.set_show_sidebar(not self.split_view.get_show_sidebar())

    def _on_tare_result(self, _monitor, ok):
        self.show_toast(_("Tare sent") if ok else _("This scale didn’t accept the tare command"))

    def _on_supported_scales(self, *_args):
        names = sorted({name for _vid, _pid, name in SCALES})
        dialog = Adw.AlertDialog(heading=_("Supported Scales"), body="\n".join(names))
        dialog.add_response("close", _("_Close"))
        dialog.present(self)

    def _on_copy_setup_command(self, *_args):
        selected = self.monitor.selected
        if selected is None:
            return
        command = presenter.udev_setup_command(selected.info.vid, selected.info.pid)
        self.copy_to_clipboard(command, toast=_("Setup command copied"))

    # Toasts

    def show_toast(self, title):
        self.toast_overlay.add_toast(Adw.Toast(title=title))

    def show_undo_toast(self, title, on_undo):
        self.dismiss_undo_toast()
        toast = Adw.Toast(title=title, button_label=_("Undo"))
        toast.connect("button-clicked", lambda *_args: on_undo())
        toast.connect("dismissed", self._on_undo_toast_dismissed)
        self._undo_toast = toast
        self.toast_overlay.add_toast(toast)
        return toast

    def dismiss_undo_toast(self):
        toast, self._undo_toast = self._undo_toast, None
        if toast is not None:
            toast.dismiss()

    def _on_undo_toast_dismissed(self, toast):
        if self._undo_toast is toast:
            self._undo_toast = None
