# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

pytest = find_program('pytest', 'pytest-3', required: false)
if pytest.found()
  test('pytest', pytest,
    args: ['-c', meson.project_source_root() / 'pytest.ini', meson.project_source_root() / 'tests'],
    workdir: meson.project_source_root(),
    timeout: 120,
  )
endif
