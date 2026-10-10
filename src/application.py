# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import os
from gettext import gettext as _

from gi.repository import Adw, Gio, GLib, Gtk

from .history.store import HistoryStore
from .history_panel import HistoryPanel
from .preferences import HowHeavyPreferences
from .scale import fake
from .scale.backend import UsbBackend
from .scale.monitor import ScaleMonitor
from .window import HowHeavyWindow

APP_ID = "io.github.CasualClark.HowHeavy"
RESOURCE_PATH = "/io/github/CasualClark/HowHeavy"


class HowHeavyApplication(Adw.Application):
    def __init__(self, version):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
                         resource_base_path=RESOURCE_PATH)
        self.version = version
        self.settings = None
        self.monitor = None
        self.store = None
        self._add_action("quit", lambda *_args: self.quit(), ["<Control>q"])
        self._add_action("preferences", self._on_preferences, ["<Control>comma"])
        self._add_action("shortcuts", self._on_shortcuts, ["<Control>question"])
        self._add_action("about", self._on_about)
        self.set_accels_for_action("win.tare", ["<Control>t"])
        self.set_accels_for_action("win.toggle-history", ["F9"])
        self.set_accels_for_action("win.export-history", ["<Control>e"])

    def _add_action(self, name, callback, accels=None):
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.add_action(action)
        if accels:
            self.set_accels_for_action(f"app.{name}", accels)

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.settings = Gio.Settings.new(APP_ID)
        scenario = os.environ.get("HOW_HEAVY_FAKE_SCALE")
        backend = fake.scenario(scenario) if scenario else UsbBackend()
        # Fake runs keep their own history so they never touch real weighings.
        history_file = "history-fake.json" if scenario else "history.json"
        self.store = HistoryStore(os.path.join(GLib.get_user_data_dir(), "how-heavy", history_file))
        self.store.load()
        self.monitor = ScaleMonitor(backend)
        self.monitor.start()

    def do_activate(self):
        window = self.props.active_window
        if window is None:
            window = HowHeavyWindow(application=self, settings=self.settings,
                                    monitor=self.monitor, store=self.store)
            window.history_panel = HistoryPanel(window)
        window.present()

    def do_shutdown(self):
        if self.monitor is not None:
            self.monitor.stop()
        Adw.Application.do_shutdown(self)

    def _on_preferences(self, *_args):
        HowHeavyPreferences(self.settings).present(self.props.active_window)

    def _on_shortcuts(self, *_args):
        builder = Gtk.Builder.new_from_resource(f"{RESOURCE_PATH}/shortcuts.ui")
        builder.get_object("shortcuts_dialog").present(self.props.active_window)

    def _on_about(self, *_args):
        about = Adw.AboutDialog(
            application_name=_("How Heavy"),
            application_icon=APP_ID,
            developer_name="Oakley Clark",
            version=self.version,
            website="https://github.com/CasualClark/HowHeavy",
            issue_url="https://github.com/CasualClark/HowHeavy/issues",
            license_type=Gtk.License.GPL_3_0,
            copyright="© 2026 Oakley Clark",
            developers=["Oakley Clark https://github.com/CasualClark"],
        )
        about.add_credit_section(_("Based on usbscale by"), ["Eric Jiang https://github.com/erjiang/usbscale"])
        about.add_legal_section("usbscale", "© 2011–2023 Eric Jiang", Gtk.License.GPL_3_0, None)
        about.present(self.props.active_window)
