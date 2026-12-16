"""Every line of the package and its tests that names the code set's
release date writes the release in its one exact form,
ICD-10-CM FY2027 (October 1, 2026 release), on that line, and so do the
three texts the MCP server sends.
"""

import pathlib
import unittest

from medcode_eval import mcp

ROOT = pathlib.Path(__file__).resolve().parent.parent
RELEASE = "ICD-10-CM FY2027 (October 1, 2026 release)"
DATE = RELEASE[RELEASE.index("(") + 1:RELEASE.index(" release")]


class ReleaseStringTests(unittest.TestCase):

    def test_every_py_line_that_names_the_date_names_the_release(self):
        bad = []
        for folder in ("medcode_eval", "tests"):
            for path in sorted((ROOT / folder).rglob("*.py")):
                lines = path.read_text(encoding="utf-8").splitlines()
                for number, line in enumerate(lines, 1):
                    if DATE in line and RELEASE not in line:
                        bad.append("%s:%d" % (path.relative_to(ROOT), number))
        self.assertEqual(bad, [])

    def test_the_server_texts_name_the_release(self):
        for text in (mcp.INSTRUCTIONS, mcp.DESCRIPTION, mcp.INFO_DESCRIPTION):
            self.assertIn(RELEASE, text)


if __name__ == "__main__":
    unittest.main()
