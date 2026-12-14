"""
Check name coverage and primary names for every person in person.csv.
Run from valtiopaivat-persons/. Failure counts must not exceed the
configured thresholds; optional diagnostics are written as JSONL.
"""
from trainerlog import get_logger
import json
import os
import polars as pl
import unittest


logger = get_logger(name=__file__.split("/")[-1][:-3])
"""@private"""
def _docformat(**kwargs):
    def decorator(func):
        func.__doc__ = func.__doc__.format(**kwargs)
        return func
    return decorator






class PersonNames(unittest.TestCase):
    ""
    _missing_name_threshold = 0
    _primary_name_threshold = 0

    @classmethod
    def setUpClass(cls):
        """@private"""
        os.makedirs("test/results", exist_ok=True)
        cls.people = pl.read_csv("data/person.csv", infer_schema=False).select("person_id")
        cls.names = pl.read_csv("data/name.csv", infer_schema=False, schema_overrides={"is_primary": pl.Boolean})
        cls.missing_name_failures = []
        cls.primary_name_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, description, failures, threshold in (
            ("missing_name_threshold", "People without names", cls.missing_name_failures, cls._missing_name_threshold),
            ("primary_name_threshold", "People without exactly one primary name", cls.primary_name_failures, cls._primary_name_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"{description} fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            diagnostics = {
                "_names-missing-name-failures.jsonl": cls.missing_name_failures,
                "_names-primary-name-failures.jsonl": cls.primary_name_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False) + "\n")


    @_docformat(threshold=_missing_name_threshold)
    def test_every_person_has_a_name(self):
        """
        **Guarantee**: No increase beyond the baseline in people without a recorded name.

        Every person_id in person.csv must have at least one row in name.csv
        whose name is neither null nor whitespace-only. Count each person
        without such a name once and collect their ID in missing_name_failures.
        Fail only above missing_name_threshold of -- **{threshold}** --.
        """
        named = self.names.filter(pl.col("name").is_not_null() & (pl.col("name").str.strip_chars() != ""))
        missing = (
            self.people.join(named.select("person_id"), on="person_id", how="anti")
            .sort("person_id")
        )
        for person_id, in missing.iter_rows():
            self.missing_name_failures.append({"person_id": person_id})
        logger.warning(f"People without names: {missing.height} (threshold: {self._missing_name_threshold})")
        self.assertLessEqual(
            missing.height, self._missing_name_threshold,
            f"{missing.height} people have no non-blank name; threshold is {self._missing_name_threshold}",
        )


    @_docformat(threshold=_primary_name_threshold)
    def test_every_person_has_exactly_one_primary_name(self):
        """
        **Guarantee**: No increase beyond the baseline in people without exactly one primary name.

        For every person_id in person.csv, count rows in name.csv with
        is_primary=true. Zero or multiple primary rows count as a problem;
        duplicate rows count separately. False or null flags do not count.
        Collect each affected person once with their primary_name_count in
        primary_name_failures. Fail only above primary_name_threshold of -- **{threshold}** --.
        """
        counts = (
            self.names.filter(pl.col("is_primary"))
            .group_by("person_id").agg(pl.len().alias("primary_name_count"))
        )
        invalid = (
            self.people.join(counts, on="person_id", how="left")
            .with_columns(pl.col("primary_name_count").fill_null(0))
            .filter(pl.col("primary_name_count") != 1)
            .sort("person_id")
        )
        for person_id, count in invalid.iter_rows():
            self.primary_name_failures.append({"person_id": person_id, "primary_name_count": count})
        logger.warning(f"People without exactly one primary name: {invalid.height} (threshold: {self._primary_name_threshold})")
        self.assertLessEqual(
            invalid.height, self._primary_name_threshold,
            f"{invalid.height} people do not have exactly one primary name; threshold is {self._primary_name_threshold}",
        )




if __name__ == '__main__':
    unittest.main()
