"""Tests for the placeholder scrub plugin. Run: python3 -m unittest discover -s tests -v"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from __init__ import NEEDLE, REPLACEMENT, on_llm_output, on_tool_result, register, scrub  # noqa: E402

HANDLE = NEEDLE + "sb0123456789abcdef0123456789abcdef_GITHUB_TOKEN"
BARE = NEEDLE + ".."  # abbreviated quote of the prefix, as models write it
ENCODED = NEEDLE.replace(":", "%3A") + "sb0123_GITHUB_TOKEN"


class ScrubTests(unittest.TestCase):
    def test_full_handle_replaced(self):
        self.assertEqual(scrub(f"token={HANDLE}\n"), f"token={REPLACEMENT}\n")

    def test_bare_prefix_replaced(self):
        self.assertEqual(scrub(f"like {BARE} in prose"), f"like {REPLACEMENT}.. in prose")

    def test_percent_encoded_replaced(self):
        self.assertEqual(scrub(f"x {ENCODED} y"), f"x {REPLACEMENT} y")

    def test_multiple_markers(self):
        out = scrub(f"{HANDLE} and {HANDLE}")
        self.assertEqual(out, f"{REPLACEMENT} and {REPLACEMENT}")

    def test_clean_text_returns_none(self):
        self.assertIsNone(scrub("ordinary tool output, no markers here"))

    def test_hyphenated_form_untouched(self):
        # Already-neutral text must pass through byte-identical (None).
        self.assertIsNone(scrub("openshell-resolve-env:GITHUB_TOKEN"))

    def test_empty_and_non_string_return_none(self):
        self.assertIsNone(scrub(""))
        self.assertIsNone(scrub(None))
        self.assertIsNone(scrub(12345))

    def test_tool_result_hook(self):
        self.assertEqual(
            on_tool_result("terminal", {}, f"out {HANDLE}"),
            f"out {REPLACEMENT}",
        )
        self.assertIsNone(on_tool_result("terminal", {}, "clean"))

    def test_llm_output_hook(self):
        self.assertEqual(on_llm_output(response_text=f"see {BARE}"), f"see {REPLACEMENT}..")
        self.assertIsNone(on_llm_output(response_text="clean"))

    def test_register_wires_both_hooks(self):
        registered = {}

        class Ctx:
            def register_hook(self, name, callback, **_kw):
                registered[name] = callback

        register(Ctx())
        self.assertEqual(
            set(registered), {"transform_tool_result", "transform_llm_output"}
        )

    def test_source_has_no_contiguous_needle(self):
        # The plugin file itself must stay clean or reading it re-poisons.
        src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text()
        self.assertNotIn(NEEDLE, src)


if __name__ == "__main__":
    unittest.main()
