# How Heavy

Read the weight from a USB postal scale in a clean GNOME app. How Heavy shows
the live weight, the billable weight rounded up the way carriers charge, copies
either with one click, and keeps a history of everything you weigh, with notes
and CSV export.

How Heavy is based on [usbscale](https://github.com/erjiang/usbscale) by Eric
Jiang.

## Supported scales

Any scale listed in [`third_party/usbscale/scales.h`](third_party/usbscale/scales.h),
including Dymo M5/M10/M25/S180, Stamps.com 510 and stainless 5 lb/35 lb, USPS
PS311 and DS25, Mettler Toledo, Fairbanks SCB-R9000, and Pitney Bowes 397-B.
To add a scale, send its USB IDs upstream to usbscale.

## Installing

### AppImage

Download `How_Heavy-<version>-anylinux-x86_64.AppImage` (or `aarch64` for ARM)
from [Releases](https://github.com/CasualClark/HowHeavy/releases), then make it
executable and run it:

```bash
chmod +x How_Heavy-*-anylinux-x86_64.AppImage
./How_Heavy-*-anylinux-x86_64.AppImage
```

It bundles everything it needs, including GTK and libadwaita, so it runs on any
recent Linux distribution and doesn't need FUSE. AppImageLauncher can't
integrate it into your app menu.

### Flatpak

How Heavy isn't on Flathub yet. To install the Flatpak, build it from source
(see [Building](#building)).

Either way, set up your scale once as described below.

## Setting up your scale (once)

Linux only lets apps use a USB scale if a udev rule allows it. Neither the
Flatpak nor the AppImage can install that rule, so How Heavy shows a **Copy
Setup Command** button when it finds a scale it can't open. Paste the command
into a terminal. For a Stamps.com Model 510, it looks like this:

```bash
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="1446", ATTR{idProduct}=="6a73", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-how-heavy.rules && sudo udevadm control --reload && sudo udevadm trigger
```

To allow every supported scale, install
[`data/70-how-heavy.rules`](data/70-how-heavy.rules) as
`/etc/udev/rules.d/70-how-heavy.rules` instead. `TAG+="uaccess"` gives access
only to whoever is logged in at the machine. The file name must sort before
systemd's `73-seat-late.rules`.

## Permissions

The Flatpak asks only for display access and USB access. It requests no
network, file, or host access. CSV export goes through the system's save
dialog. USB access uses `--device=usb` limited to the supported scales' IDs.

The AppImage isn't sandboxed, so it runs with your user's normal permissions.
How Heavy itself still makes no network connections.

## Building

```bash
flatpak-builder --user --install --force-clean --install-deps-from=flathub build-dir io.github.CasualClark.HowHeavy.json
flatpak run io.github.CasualClark.HowHeavy
```

The build runs the test suite. To try the app without a scale, set
`HOW_HEAVY_FAKE_SCALE` to `packages`, `no-permission`, `two-scales`, or
`faults`:

```bash
flatpak run --env=HOW_HEAVY_FAKE_SCALE=packages io.github.CasualClark.HowHeavy
```

Fake runs keep their history in `history-fake.json`, separate from real
weighings.

### AppImage

```bash
build-aux/appimage/build.sh
```

This builds in pkgforge's Arch container with podman and writes the AppImage to
`dist/`. It bundles GTK, libadwaita, Python and glibc with
[quick-sharun](https://github.com/pkgforge-dev/Anylinux-AppImages), so it runs
on distros whose libadwaita is older than the 1.8 How Heavy needs. Pushing a
`v*` tag builds x86_64 and aarch64 AppImages in GitHub Actions and attaches
them to that release.

## Development

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install pytest==9.1.1 pyusb==1.3.1
.venv/bin/python -m pytest
.venv/bin/python tools/read_scale.py 5   # print raw reports from a real scale
```

After updating `third_party/usbscale/scales.h`, run
`python3 tools/gen_devices.py` and follow
[`third_party/usbscale/README.md`](third_party/usbscale/README.md).

## License

GPL-3.0-or-later. See [COPYING](COPYING).

The scale protocol and USB code in `src/scale/` are ported from
[usbscale](https://github.com/erjiang/usbscale), © 2011–2023 Eric Jiang, which
is also GPL-3.0-or-later. The list of supported scales comes from usbscale's
`scales.h`. See [`third_party/usbscale/`](third_party/usbscale/README.md).

### Third-party software

How Heavy talks to scales through [pyusb](https://github.com/pyusb/pyusb)
(BSD-3-Clause) and [libusb](https://libusb.info) (LGPL-2.1-or-later), and its
interface is built with [GTK](https://gtk.org) and
[libadwaita](https://gnome.pages.gitlab.gnome.org/libadwaita/) (both
LGPL-2.1-or-later) through [PyGObject](https://pygobject.gnome.org)
(LGPL-2.1-or-later). Its interface files are compiled with
[blueprint-compiler](https://gitlab.gnome.org/GNOME/blueprint-compiler)
(LGPL-3.0-or-later), which isn't shipped.

The Flatpak bundles pyusb and runs on the GNOME runtime from Flathub. The
AppImage bundles all of the above plus Python, glibc and the other libraries
they need, packed with [quick-sharun](https://github.com/pkgforge-dev/Anylinux-AppImages)
(MIT). Each release has a `How_Heavy-<version>-anylinux-<arch>-THIRD-PARTY.md`
listing every bundled package with its version, license and source. The same
file and each package's license texts are inside the AppImage under
`share/licenses/`.
