from gi.repository import Adw, Gtk


@Gtk.Template(resource_path="/io/github/CasualClark/HowHeavy/window.ui")
class HowHeavyWindow(Adw.ApplicationWindow):
    __gtype_name__ = "HowHeavyWindow"

    def __init__(self, *, settings, monitor, store, **kwargs):
        super().__init__(**kwargs)
        self.settings = settings
        self.monitor = monitor
        self.store = store
