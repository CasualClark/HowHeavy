# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from .application import HowHeavyApplication  # noqa: E402


def main(version):
    return HowHeavyApplication(version).run(sys.argv)
