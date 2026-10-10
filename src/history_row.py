# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from datetime import datetime

from gi.repository import Gdk, Gio, GLib, GObject, Gtk

from . import presenter, weight


def _set_class(widget, name, enabled):
    if enabled:
        widget.add_css_class(name)
    else:
        widget.remove_css_class(name)


@Gtk.Template(resource_path="/io/github/CasualClark/HowHeavy/history_row.ui")
class HistoryRow(Gtk.ListBoxRow):
    __gtype_name__ = "HowHeavyHistoryRow"
    __gsignals__ = {
        "note-edited": (GObject.SignalFlags.RUN_LAST, None, (str,)),
        "delete-requested": (GObject.SignalFlags.RUN_LAST, None, ()),
        "copy-requested": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    note_label = Gtk.Template.Child()
    time_label = Gtk.Template.Child()
    weight_label = Gtk.Template.Child()
    row_menu = Gtk.Template.Child()

    def __init__(self, entry, display_unit):
        super().__init__()
        self.entry = entry
        self.display_unit = display_unit

        actions = Gio.SimpleActionGroup()
        for name, signal in (("copy-weight", "copy-requested"), ("delete", "delete-requested")):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_args, s=signal: self.emit(s))
            actions.add_action(action)
        self.insert_action_group("row", actions)

        right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right_click.connect("pressed", lambda _g, _n, x, y: self._show_menu(x, y))
        self.add_controller(right_click)
        long_press = Gtk.GestureLongPress()
        long_press.connect("pressed", lambda _g, x, y: self._show_menu(x, y))
        self.add_controller(long_press)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key_pressed)
        self.add_controller(keys)

        self.note_label.connect("notify::editing", self._on_editing_changed)
        self.refresh()

    def set_display_unit(self, display_unit):
        self.display_unit = display_unit
        self.refresh()

    def refresh(self):
        entry = self.entry
        if not self.note_label.get_editing():
            text, dimmed = presenter.note_display(entry.note, entry.number)
            self.note_label.set_text(text)
            _set_class(self.note_label, "dimmed", dimmed)
        self.time_label.set_label(presenter.format_row_time(entry.time, datetime.now().astimezone()))
        self.weight_label.set_label(weight.format_weight(entry.value, entry.unit_code, self.display_unit))

    def _on_editing_changed(self, label, _pspec):
        if label.get_editing():
            if not self.entry.note:
                label.set_text("")
                _set_class(label, "dimmed", False)
            return
        note = presenter.resolve_note(self.entry.note, self.entry.number, label.get_text())
        if note != self.entry.note:
            self.emit("note-edited", note)
        else:
            self.refresh()

    def _on_key_pressed(self, _controller, keyval, _keycode, _state):
        if keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete) and not self.note_label.get_editing():
            self.emit("delete-requested")
            return True
        return False

    def _show_menu(self, x, y):
        popover = Gtk.PopoverMenu.new_from_model(self.row_menu)
        popover.set_parent(self)
        popover.set_has_arrow(False)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        popover.set_pointing_to(rect)
        popover.connect("closed", lambda p: GLib.idle_add(p.unparent))
        popover.popup()
