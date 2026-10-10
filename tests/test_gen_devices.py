# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("gen_devices", ROOT / "tools" / "gen_devices.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def _scales():
    return gen.parse_scales_h(gen.SCALES_H.read_text(encoding="utf-8"))


def test_vendored_scales_h_has_13_entries_in_file_order():
    scales = _scales()
    assert len(scales) == 13
    assert scales[0] == (0x1446, 0x6A73, "Stamps.com Model 510 5LB Scale")
    assert scales[-1] == (0x1446, 0x6A79, "USPS DS25 25lb postage scale, Royal / X.J.GROUP")


def test_entries_without_their_own_comment_reuse_the_previous_name():
    names = {(vid, pid): name for vid, pid, name in _scales()}
    assert names[(0x0EB8, 0xF000)] == "Mettler Toledo"
    assert names[(0x0EB8, 0xF001)] == "Mettler Toledo"


def test_name_is_first_line_of_a_multiline_comment_block():
    text = """
uint16_t scales[][2] = {\\
    // First line
    //   second line
    {0x0001, 0x0002},
    {0x0003, 0x0004}
};
"""
    assert gen.parse_scales_h(text) == [(1, 2, "First line"), (3, 4, "First line")]


def test_entry_with_no_comment_gets_a_fallback_name():
    text = "uint16_t scales[][2] = {\\\n    {0xABCD, 0x0001}\n};\n"
    assert gen.parse_scales_h(text) == [(0xABCD, 0x0001, "USB Scale (abcd:0001)")]


def test_rule_line_uses_lowercase_hex_and_uaccess():
    assert gen.rule_line(0x1446, 0x6A73) == (
        'SUBSYSTEM=="usb", ATTR{idVendor}=="1446", ATTR{idProduct}=="6a73", TAG+="uaccess"'
    )


def test_usb_finish_args():
    assert gen.usb_finish_args([(0x0EB8, 0xF000, "x")]) == ["--usb=vnd:0eb8+dev:f000"]


def test_generated_files_are_up_to_date():
    scales = _scales()
    assert gen.DEVICES_PY.read_text(encoding="utf-8") == gen.render_devices_py(scales)
    assert gen.RULES.read_text(encoding="utf-8") == gen.render_rules(scales)


def test_devices_module_matches_scales_h():
    from how_heavy.scale.devices import SCALES

    assert SCALES == _scales()



def test_manifest_usb_filters_match_scales_h():
    import json

    manifest = json.loads((ROOT / "io.github.CasualClark.HowHeavy.json").read_text(encoding="utf-8"))
    finish_args = manifest["finish-args"]
    usb_filters = [arg for arg in finish_args if arg.startswith("--usb=")]
    if "--device=all" in finish_args:  # sandbox test fell back; filters would be meaningless
        assert usb_filters == []
    else:
        assert "--device=usb" in finish_args
        assert usb_filters == gen.usb_finish_args(_scales())
