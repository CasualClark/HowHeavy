#!/bin/sh
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

# Builds the AppImage locally in the same Arch container CI uses.
# Needs podman. The AppImage lands in dist/.

set -eu

root=$(cd "$(dirname "$0")/../.." && pwd)
exec podman run --rm \
	--network host \
	--volume "$root:/src" \
	--workdir /src \
	ghcr.io/pkgforge-dev/archlinux:latest \
	sh build-aux/appimage/container-build.sh
