# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from datetime import date, datetime
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Gio, GLib, Gtk

from . import weight
from .history.capture import Add, Capture, Update
from .history.csv_export import default_filename, to_csv
from .history_row import HistoryRow
from .scale.monitor import READING


class HistoryPanel:
    """Wires the sidebar list, automatic capture, and export to the window."""

    def __init__(self, window):
        self.window = window
        self.store = window.store
        self.settings = window.settings
        self.monitor = window.monitor
        self.capture = Capture()
        self._clear_toast = None
        self.list = window.history_list

        self.list.bind_model(self.store.model, self._create_row)
        self.store.model.connect("items-changed", lambda *_args: self._update_state())
        self.store.connect("save-failed", lambda *_args: window.show_toast(_("Couldn’t save history")))
        self.settings.connect("changed::display-unit", lambda *_args: self._refresh_rows())
        self.monitor.connect("notify::reading", self._on_reading)
        self.monitor.connect("notify::state", self._on_state)
        self.monitor.connect("notify::selected", lambda *_args: self.capture.disconnected())

        self._export_action = self._add_action("export-history", self._on_export)
        self._clear_action = self._add_action("clear-history", self._on_clear)
        self._update_state()
        if self.store.was_reset:
            window.show_toast(_("History couldn’t be read and was reset"))

    def _add_action(self, name, callback):
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.window.add_action(action)
        return action

    # Rows

    def _create_row(self, entry):
        row = HistoryRow(entry, self.settings.get_string("display-unit"))
        row.connect("note-edited", self._on_note_edited)
        row.connect("delete-requested", self._on_delete_requested)
        row.connect("copy-requested", self._on_copy_requested)
        return row

    def _rows(self):
        index = 0
        while (row := self.list.get_row_at_index(index)) is not None:
            yield row
            index += 1

    def _row_for(self, number):
        return next((row for row in self._rows() if row.entry.number == number), None)

    def _refresh_rows(self):
        unit = self.settings.get_string("display-unit")
        for row in self._rows():
            row.set_display_unit(unit)

    def _update_state(self):
        has_rows = self.store.model.get_n_items() > 0
        self.window.history_stack.set_visible_child_name("list" if has_rows else "empty")
        self._export_action.set_enabled(has_rows)
        self._clear_action.set_enabled(has_rows)

    # Capture

    def _on_reading(self, *_args):
        reading = self.monitor.reading
        if self.monitor.state != READING or reading is None:
            return
        event = self.capture.feed(reading, datetime.now().astimezone().replace(microsecond=0))
        if isinstance(event, Add):
            if self._clear_toast is not None:
                # Undoing a clear after new rows arrive would renumber them; drop the offer.
                self._clear_toast.dismiss()
                self._clear_toast = None
            selected = self.monitor.selected
            entry = self.store.add(event.value, event.unit_code, event.time,
                                   selected.title if selected else "")
            self.capture.attach(entry.number)
        elif isinstance(event, Update):
            self.store.update(event.row_id, event.value, event.unit_code, event.time)
            row = self._row_for(event.row_id)
            if row is not None:
                row.refresh()

    def _on_state(self, *_args):
        if self.monitor.state != READING:
            self.capture.disconnected()

    # Row actions

    def _on_note_edited(self, row, note):
        self.store.set_note(row.entry.number, note)
        row.refresh()

    def _on_delete_requested(self, row):
        number = row.entry.number
        label = row.entry.note or str(number)
        removed = self.store.delete(number)
        if removed is None:
            return
        self.capture.row_deleted(number)
        self.window.show_undo_toast(
            _("Removed “{name}”").format(name=label), lambda: self.store.undo_delete(removed))

    def _on_copy_requested(self, row):
        entry = row.entry
        self.window.copy_to_clipboard(weight.copy_weight_text(
            entry.value, entry.unit_code, self.settings.get_string("display-unit")))

    # Menu actions

    def _on_clear(self, *_args):
        snapshot = self.store.clear()
        if self.capture.row_id is not None:
            self.capture.row_deleted(self.capture.row_id)
        self._clear_toast = self.window.show_undo_toast(
            _("History cleared"), lambda: self.store.restore(snapshot))

    def _on_export(self, *_args):
        dialog = Gtk.FileDialog(title=_("Export History"), initial_name=default_filename(date.today()))
        dialog.save(self.window, None, self._on_export_chosen)

    def _on_export_chosen(self, dialog, result):
        try:
            file = dialog.save_finish(result)
        except GLib.Error as err:
            if err.domain != "gtk-dialog-error-quark":
                self.window.show_toast(_("Couldn’t export history"))
            return
        text = to_csv(self.store.entries_chronological(),
                      self.settings.get_string("display-unit"),
                      self.settings.get_string("billable-rounding"))
        try:
            file.replace_contents(text.encode("utf-8"), None, False,
                                  Gio.FileCreateFlags.REPLACE_DESTINATION, None)
        except GLib.Error as err:
            self.window.show_toast(_("Couldn’t export history: {error}").format(error=err.message))
            return
        count = self.store.model.get_n_items()
        self.window.show_toast(
            ngettext("Exported {count} weighing", "Exported {count} weighings", count).format(count=count))
