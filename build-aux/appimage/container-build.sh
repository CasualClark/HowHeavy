#!/bin/sh
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

# Builds the AppImage inside ghcr.io/pkgforge-dev/archlinux, from the source
# tree in the current directory. CI and build-aux/appimage/build.sh both run it.
#
# The AppImage bundles GTK, libadwaita, Python and glibc with pkgforge's
# quick-sharun (https://github.com/pkgforge-dev/Anylinux-AppImages), so it
# runs on distros whose libadwaita is older than the 1.8 How Heavy needs.

set -eu

# Pinned pkgforge tooling. quick-sharun checks the hashes of what it downloads.
SETUP_ACTION_COMMIT=ba7321e11074f9e387a0634e653d09b115d576cd
ANYLINUX_COMMIT=b00d53f92c825818f3d86c77bad577d79acc17d2
ANYLINUX_RAW=https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/$ANYLINUX_COMMIT/useful-tools

SRC=$PWD
BUILD=/tmp/how-heavy-build
WORK=/tmp/how-heavy-appdir
APP_ID=io.github.CasualClark.HowHeavy

echo "Installing the packaging tools..."
curl -fsSL --retry 5 -o /tmp/anylinux-setup.sh \
	"https://raw.githubusercontent.com/pkgforge-dev/anylinux-setup-action/$SETUP_ACTION_COMMIT/setup.sh"
QUICK_SHARUN=$ANYLINUX_RAW/quick-sharun.sh \
DEBLOATED_PACKAGES=$ANYLINUX_RAW/get-debloated-pkgs.sh \
MAKE_AUR_PACKAGE=$ANYLINUX_RAW/make-aur-package.sh \
	sh /tmp/anylinux-setup.sh

echo "Installing build and runtime dependencies..."
pacman -Syu --noconfirm --needed \
	appstream \
	blueprint-compiler \
	dconf \
	desktop-file-utils \
	gdk-pixbuf2 \
	gtk4 \
	hicolor-icon-theme \
	libadwaita \
	libusb \
	licenses \
	meson \
	python \
	python-gobject \
	python-pytest \
	python-pyusb
get-debloated-pkgs --add-common --prefer-nano

echo "Building How Heavy into /usr..."
meson setup "$BUILD" "$SRC" --prefix=/usr --buildtype=release
meson compile -C "$BUILD"
meson test -C "$BUILD" --print-errorlogs
meson install -C "$BUILD"
# quick-sharun bundles every installed Python package; drop the build-only ones.
pacman -Rns --noconfirm blueprint-compiler meson python-pytest
VERSION=$(sed -n "s/^  version: '\(.*\)',$/\1/p" "$SRC/meson.build")

echo "Deploying to an AppDir..."
mkdir -p "$WORK"
cd "$WORK"
export ARCH="$(uname -m)"
export VERSION
export OUTPATH="$SRC/dist"
export ICON=/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg
export DESKTOP=/usr/share/applications/$APP_ID.desktop
export DEPLOY_PYTHON=1
export DEPLOY_GTK=1
export GTK_DIR=gtk-4.0
export DEPLOY_LOCALE=1
export STARTUPWMCLASS=$APP_ID
export GTK_CLASS_FIX=1
export UPINFO="gh-releases-zsync|CasualClark|HowHeavy|latest|*$ARCH.AppImage.zsync"

quick-sharun /usr/bin/how-heavy \
	/usr/lib/libgirepository* \
	/usr/lib/libusb-1.0.so*

# The launcher has the /usr install paths baked in; point them into the AppImage.
launcher=./AppDir/bin/how-heavy
sed -i \
	-e '/^pkgdatadir = /c\pkgdatadir = os.getenv("SHARUN_DIR", "/usr") + "/share/how-heavy"' \
	-e '/^localedir = /c\localedir = os.getenv("SHARUN_DIR", "/usr") + "/share/locale"' \
	"$launcher"
grep -q '^pkgdatadir = os.getenv' "$launcher"
grep -q '^localedir = os.getenv' "$launcher"

python3 "$SRC/build-aux/appimage/third_party_notices.py" ./AppDir \
	"$OUTPATH/How_Heavy-$VERSION-anylinux-$ARCH-THIRD-PARTY.md"

quick-sharun --make-appimage
quick-sharun --test "$OUTPATH"/*.AppImage
