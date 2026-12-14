"""
Check birth and death dates in person.csv. Run from valtiopaivat-persons/.
When both dates are present, death must be later at their shared precision.
Dates may contain a year, a year and month, or a full date.
Failure counts must not exceed the configured thresholds.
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




class PersonDates(unittest.TestCase):
    ""
    _birthdate_failure_threshold = 5
    _death_date_failure_threshold = 3
    _minimum_age_failure_threshold = 4
    _maximum_age_failure_threshold = 16

    @staticmethod
    def _date_column(column):
        # Parsed dates validate calendar values. The original strings retain
        # precision for comparisons, so year-only dates do not imply January 1.
        return (
            pl.when(pl.col(column).str.contains(r"^\d{4}(?:-\d{2}){0,2}$"))
            .then(pl.coalesce([
                pl.col(column).str.to_date(format, strict=False)
                for format in ("%Y-%m-%d", "%Y-%m", "%Y")
            ]))
            .otherwise(None)
            .alias(f"{column}_parsed")
        )

    @classmethod
    def setUpClass(cls):
        """@private"""
        os.makedirs("test/results", exist_ok=True)
        cls.people = pl.read_csv("data/person.csv", infer_schema=False).with_columns(
            cls._date_column("born"), cls._date_column("dead"),
        )
        cls.minimum_age = 20
        cls.maximum_age = 90
        cls.birthdate_failures = []
        cls.death_date_failures = []
        cls.minimum_age_failures = []
        cls.maximum_age_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, failures, threshold in (
            ("birthdate_failure_threshold", cls.birthdate_failures, cls._birthdate_failure_threshold),
            ("death_date_failure_threshold", cls.death_date_failures, cls._death_date_failure_threshold),
            ("minimum_age_failure_threshold", cls.minimum_age_failures, cls._minimum_age_failure_threshold),
            ("maximum_age_failure_threshold", cls.maximum_age_failures, cls._maximum_age_failure_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"Failures fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            os.makedirs("test/results", exist_ok=True)
            diagnostics = {
                "_birthdates-birthdate-failures.jsonl": cls.birthdate_failures,
                "_birthdates-death-date-failures.jsonl": cls.death_date_failures,
                "_birthdates-minimum-age-failures.jsonl": cls.minimum_age_failures,
                "_birthdates-maximum-age-failures.jsonl": cls.maximum_age_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False, default=str) + "\n")


    @_docformat(threshold=_birthdate_failure_threshold)
    def test_birthdates_before_1900(self):
        """
        **Guarantee**: No increase beyond the baseline in unusable or post-1899 birth dates.

        Check every non-null `born` value. It must describe a real calendar
        date in YYYY, YYYY-MM or YYYY-MM-DD format, and its year must be less
        than 1900. Unsupported text, impossible dates such as 1850-02-30, and
        dates in 1900 or later are collected in birthdate_failures. A null
        birth date is not a problem for this test and is skipped.
        Fail only above birthdate_failure_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.people.filter(
                pl.col("born").is_not_null()
                & (pl.col("born_parsed").is_null() | (pl.col("born_parsed").dt.year() >= 1900))
            )
            .select(
                "person_id", "born",
                pl.when(pl.col("born_parsed").is_null()).then(pl.lit("Invalid birthdate"))
                .otherwise(pl.lit("Birthdate must be before 1900")).alias("reason"),
            )
            .sort("person_id")
        )
        for person_id, born, reason in invalid.iter_rows():
            self.birthdate_failures.append({"person_id": person_id, "born": born, "reason": reason})
        logger.warning(f"Late birth date failures: {invalid.height} (threshold: {self._birthdate_failure_threshold})")
        self.assertLessEqual(
            invalid.height, self._birthdate_failure_threshold,
            f"{invalid.height} invalid or late birth dates; threshold is {self._birthdate_failure_threshold}",
        )


    @_docformat(threshold=_death_date_failure_threshold)
    def test_death_dates_after_birthdates(self):
        """
        **Guarantee**: No increase beyond the baseline in deaths that cannot be placed after birth.

        Check rows with both `born` and `dead`; skip rows lacking either date.
        Collect a row in death_date_failures when either date cannot be parsed
        as a real calendar date in YYYY, YYYY-MM or YYYY-MM-DD format, or death
        is earlier than or equal to birth at their shared precision.
        Fail only above death_date_failure_threshold of -- **{threshold}** --.
        """
        precision = pl.min_horizontal(pl.col("born").str.len_chars(), pl.col("dead").str.len_chars())
        invalid = (
            self.people.filter(pl.col("born").is_not_null() & pl.col("dead").is_not_null())
            .with_columns(
                pl.when(pl.col("born_parsed").is_null()).then(pl.lit("Invalid birthdate"))
                .when(pl.col("dead_parsed").is_null()).then(pl.lit("Invalid death date"))
                .when(pl.col("dead").str.slice(0, precision) <= pl.col("born").str.slice(0, precision))
                .then(pl.lit("Death date must be after birthdate at their shared precision"))
                .otherwise(None).alias("reason")
            )
            .filter(pl.col("reason").is_not_null())
            .select("person_id", "born", "dead", "reason")
            .sort("person_id")
        )
        for person_id, born, dead, reason in invalid.iter_rows():
            self.death_date_failures.append({
                "person_id": person_id, "born": born, "dead": dead, "reason": reason,
            })
        logger.warning(f"Death-date failures: {invalid.height} (threshold: {self._death_date_failure_threshold})")
        self.assertLessEqual(
            invalid.height, self._death_date_failure_threshold,
            f"{invalid.height} death-date failures; threshold is {self._death_date_failure_threshold}",
        )


    @_docformat(threshold=_minimum_age_failure_threshold)
    def test_lived_at_least_minimum_age(self):
        """
        **Guarantee**: No increase beyond the baseline in people who did not reach minimum_age.

        Check rows with both `born` and `dead`. Compare at their shared precision:
        use the difference in years, subtracting one if the known death month/day
        precedes the birthday. Year-only dates use only the difference in years.
        Collect ages below minimum_age, including negative ages, and dates that cannot be
        parsed. Rows lacking either date are skipped.
        Fail only above minimum_age_failure_threshold of -- **{threshold}** --.
        """
        precision = pl.min_horizontal(pl.col("born").str.len_chars(), pl.col("dead").str.len_chars())
        before_birthday = (
            pl.col("dead").str.slice(0, precision).str.slice(5)
            < pl.col("born").str.slice(0, precision).str.slice(5)
        )
        invalid = (
            self.people.filter(pl.col("born").is_not_null() & pl.col("dead").is_not_null())
            .with_columns(
                (pl.col("dead_parsed").dt.year() - pl.col("born_parsed").dt.year()
                 - before_birthday.cast(pl.Int32)).alias("age")
            )
            .with_columns(
                pl.when(pl.col("born_parsed").is_null()).then(pl.lit("Invalid birthdate"))
                .when(pl.col("dead_parsed").is_null()).then(pl.lit("Invalid death date"))
                .when(pl.col("age") < self.minimum_age).then(pl.lit(f"Person did not reach age {self.minimum_age}"))
                .otherwise(None).alias("reason")
            )
            .filter(pl.col("reason").is_not_null())
            .select("person_id", "born", "dead", "age", "reason")
            .sort("person_id")
        )
        for person_id, born, dead, age, reason in invalid.iter_rows():
            self.minimum_age_failures.append({
                "person_id": person_id, "born": born, "dead": dead, "age": age, "reason": reason,
            })
        logger.warning(f"Minimum-age failures (age < {self.minimum_age}): {invalid.height} (threshold: {self._minimum_age_failure_threshold})")
        self.assertLessEqual(
            invalid.height, self._minimum_age_failure_threshold,
            f"{invalid.height} failures for minimum age {self.minimum_age}; threshold is {self._minimum_age_failure_threshold}",
        )


    @_docformat(threshold=_maximum_age_failure_threshold)
    def test_lived_at_most_maximum_age(self):
        """
        **Guarantee**: No increase beyond the baseline in lifespans exceeding maximum_age.

        Check rows with both birth and death dates using completed years at
        their shared precision, as in the minimum-age test. Exactly maximum_age
        is allowed. Collect older ages and unparseable dates; skip rows lacking
        either date. Fail only above maximum_age_failure_threshold of -- **{threshold}** --.
        """
        precision = pl.min_horizontal(pl.col("born").str.len_chars(), pl.col("dead").str.len_chars())
        before_birthday = (
            pl.col("dead").str.slice(0, precision).str.slice(5)
            < pl.col("born").str.slice(0, precision).str.slice(5)
        )
        invalid = (
            self.people.filter(pl.col("born").is_not_null() & pl.col("dead").is_not_null())
            .with_columns(
                (pl.col("dead_parsed").dt.year() - pl.col("born_parsed").dt.year()
                 - before_birthday.cast(pl.Int32)).alias("age")
            )
            .with_columns(
                pl.when(pl.col("born_parsed").is_null()).then(pl.lit("Invalid birthdate"))
                .when(pl.col("dead_parsed").is_null()).then(pl.lit("Invalid death date"))
                .when(pl.col("age") > self.maximum_age).then(pl.lit(f"Lifespan exceeds age {self.maximum_age}"))
                .otherwise(None).alias("reason")
            ).filter(pl.col("reason").is_not_null()).select("person_id", "born", "dead", "age", "reason").sort("person_id")
        )
        for person_id, born, dead, age, reason in invalid.iter_rows():
            self.maximum_age_failures.append({"person_id": person_id, "born": born, "dead": dead, "age": age, "reason": reason})
        logger.warning(f"Maximum-age failures (age > {self.maximum_age}): {invalid.height} (threshold: {self._maximum_age_failure_threshold})")
        self.assertLessEqual(invalid.height, self._maximum_age_failure_threshold, f"Lifespans exceeding {self.maximum_age} years exceed the failure threshold")




if __name__ == '__main__':
    unittest.main()
