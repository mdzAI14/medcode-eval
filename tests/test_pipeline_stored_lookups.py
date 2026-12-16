"""The pipeline's tools still give, for every lookup stored in
results/pipeline/, the reply that the run got: the sha256 of each reply
made again equals the stored result_sha256, and the error flag is the
stored one. Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The run's lookup (docs/pipeline_plan.md, section 10) must not change with
code_info's titles of sections and chapters, which the pipeline does not ask
for. Reads the real refdata and the stored records; sends nothing to a model.
No network.
"""

import hashlib
import json
import unittest

from medcode_eval import checker
from medcode_eval.pipeline import tools

RUNS = ("p148-b-pipeline-opus-5-5", "p148-c-pipeline-opus-5-5")
EXPECTED = {"check_codes": 7, "code_info": 65}


class TestStoredLookups(unittest.TestCase):
    def test_every_stored_lookup_gives_the_same_reply(self):
        data = checker.default_data()
        counts = {}
        for run in RUNS:
            records = sorted((checker.REPO_ROOT / "results" / "pipeline" / run
                              / "records").glob("*.json"))
            self.assertTrue(records, run)
            for path in records:
                for look in json.loads(path.read_text(encoding="utf-8")).get("lookups") or []:
                    text, err = tools.execute(look["tool"], look["input"], data)
                    where = f"{run} {path.name} {look['tool']}"
                    self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(),
                                     look["result_sha256"], where)
                    self.assertEqual(err, look["is_error"], where)
                    self.assertEqual(len(text), look["result_chars"], where)
                    counts[look["tool"]] = counts.get(look["tool"], 0) + 1
        self.assertEqual(counts, EXPECTED)

    def test_the_pipeline_lookup_has_no_section_or_chapter_title(self):
        text, err = tools.execute("code_info", {"codes": ["I11.0"]}, checker.default_data())
        self.assertIs(err, False)
        scope = json.loads(text)["codes"][0]["scope"]
        self.assertEqual([(x["type"], x["title"]) for x in scope[2:]],
                         [("section", None), ("chapter", None)])


if __name__ == "__main__":
    unittest.main()
