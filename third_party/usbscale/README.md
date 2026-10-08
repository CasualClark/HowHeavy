# usbscale (vendored)

`scales.h` and `COPYING` come from https://github.com/erjiang/usbscale at commit
`9ed1cb55a2dfd0daeb41548031a49ab756cb9114` (2025-06-14). usbscale is
GPL-3.0-or-later, © 2011–2023 Eric Jiang.

How Heavy reads its list of supported scales from `scales.h`. The weight-report
parser, the open/read sequence, and the tare command in `src/scale/` are ports
of `usbscale.c`.

## Updating

1. Copy the new `scales.h` over this one and update the commit above.
2. Run `python3 tools/gen_devices.py`. It rewrites `src/scale/devices.py` and
   `data/70-how-heavy.rules` and prints the `--usb=` lines.
3. Replace the `--usb=` lines in `io.github.CasualClark.HowHeavy.json` with the
   printed ones.
4. Run `.venv/bin/python -m pytest`. `tests/test_gen_devices.py` fails if any of
   these are out of step.
