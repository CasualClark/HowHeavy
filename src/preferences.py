# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Adw, Gtk

from .presenter import HISTORY_POSITIONS
from .weight import ROUNDING_CHOICES


@Gtk.Template(resource_path="/io/github/CasualClark/HowHeavy/preferences.ui")
class HowHeavyPreferences(Adw.PreferencesDialog):
    __gtype_name__ = "HowHeavyPreferences"

    rounding_row = Gtk.Template.Child()
    position_row = Gtk.Template.Child()

    def __init__(self, settings, **kwargs):
        super().__init__(**kwargs)
        self._settings = settings
        self._handlers = [
            self._bind_choice("billable-rounding", self.rounding_row, ROUNDING_CHOICES),
            self._bind_choice("history-position", self.position_row, HISTORY_POSITIONS),
        ]
        self.connect("closed", self._on_closed)

    def _bind_choice(self, key, row, values):
        """Keep a ComboRow's index and a string-choice key in step."""
        def from_settings(*_args):
            index = values.index(self._settings.get_string(key))
            if row.get_selected() != index:
                row.set_selected(index)

        def to_settings(*_args):
            value = values[row.get_selected()]
            if self._settings.get_string(key) != value:
                self._settings.set_string(key, value)

        from_settings()
        row.connect("notify::selected", to_settings)
        return self._settings.connect(f"changed::{key}", from_settings)

    def _on_closed(self, *_args):
        for handler in self._handlers:
            self._settings.disconnect(handler)
        self._handlers = []
