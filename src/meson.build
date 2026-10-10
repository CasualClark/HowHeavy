# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

blueprints = custom_target('blueprints',
  input: files(
    'window.blp',
    'history_row.blp',
    'preferences.blp',
    'shortcuts.blp',
  ),
  output: '.',
  command: [find_program('blueprint-compiler'), 'batch-compile', '@OUTPUT@', '@CURRENT_SOURCE_DIR@', '@INPUT@'],
)

gnome.compile_resources('how-heavy',
  'how-heavy.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
  dependencies: blueprints,
)

conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('localedir', get_option('prefix') / get_option('localedir'))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'how-heavy.in',
  output: 'how-heavy',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

install_data(
  '__init__.py',
  'application.py',
  'history_panel.py',
  'history_row.py',
  'main.py',
  'preferences.py',
  'presenter.py',
  'weight.py',
  'window.py',
  install_dir: moduledir,
)

install_data(
  'scale/__init__.py',
  'scale/backend.py',
  'scale/devices.py',
  'scale/fake.py',
  'scale/monitor.py',
  'scale/protocol.py',
  install_dir: moduledir / 'scale',
)

install_data(
  'history/__init__.py',
  'history/capture.py',
  'history/csv_export.py',
  'history/store.py',
  install_dir: moduledir / 'history',
)
