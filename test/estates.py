"""
Check estate membership for every person. Run from `valtiopaivat-persons/`.
Memberships come from representative_in.csv; meeting.csv supplies inclusive
date ranges. Different estates are allowed during non-overlapping meetings.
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




class PersonEstates(unittest.TestCase):
    ""
    _missing_estate_threshold = 1
    _invalid_reference_threshold = 1050
    _simultaneous_estate_threshold = 31
    _lifetime_membership_threshold = 112
    _underage_membership_threshold = 96
    _meeting_date_threshold = 0
    _speaker_membership_threshold = 13
    _speaker_date_threshold = 0

    @staticmethod
    def _read_rows(path, schema_overrides=None):
        return pl.read_csv(path, infer_schema=False, schema_overrides=schema_overrides)

    @staticmethod
    def _date_column(column):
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
        cls.people = cls._read_rows("data/person.csv").with_columns(
            cls._date_column("born"), cls._date_column("dead"),
        )
        cls.estates = cls._read_rows("data/estate.csv")
        cls.memberships = cls._read_rows("data/representative_in.csv")
        cls.meetings = cls._read_rows("data/meeting.csv").rename({"start": "start_raw", "end": "end_raw"}).with_columns(
            pl.col("start_raw").str.to_date("%Y-%m-%d", strict=False).alias("start"),
            pl.col("end_raw").str.to_date("%Y-%m-%d", strict=False).alias("end"),
        )
        cls.speakers = cls._read_rows("data/speaker.csv").with_columns(cls._date_column("start"), cls._date_column("end"))
        cls.minimum_age = 20
        cls.missing_estate_failures = []
        cls.invalid_reference_failures = []
        cls.simultaneous_estate_failures = []
        cls.lifetime_membership_failures = []
        cls.underage_membership_failures = []
        cls.meeting_date_failures = []
        cls.speaker_membership_failures = []
        cls.speaker_date_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, description, failures, threshold in (
            ("missing_estate_threshold", "Missing estate memberships", cls.missing_estate_failures, cls._missing_estate_threshold),
            ("invalid_reference_threshold", "Unknown estate or meeting references",
             cls.invalid_reference_failures, cls._invalid_reference_threshold),
            ("simultaneous_estate_threshold", "Overlapping memberships in different estates",
             cls.simultaneous_estate_failures, cls._simultaneous_estate_threshold),
            ("lifetime_membership_threshold", "Memberships outside recorded lifetimes",
             cls.lifetime_membership_failures, cls._lifetime_membership_threshold),
            ("underage_membership_threshold", f"Memberships before age {cls.minimum_age}",
             cls.underage_membership_failures, cls._underage_membership_threshold),
            ("meeting_date_threshold", "Invalid meeting dates", cls.meeting_date_failures, cls._meeting_date_threshold),
            ("speaker_membership_threshold", "Inconsistent speaker memberships", cls.speaker_membership_failures, cls._speaker_membership_threshold),
            ("speaker_date_threshold", "Invalid speaker dates", cls.speaker_date_failures, cls._speaker_date_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"{description} fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            diagnostics = {
                "_estates-missing-estate-failures.jsonl": cls.missing_estate_failures,
                "_estates-invalid-reference-failures.jsonl": cls.invalid_reference_failures,
                "_estates-simultaneous-estate-failures.jsonl": cls.simultaneous_estate_failures,
                "_estates-lifetime-membership-failures.jsonl": cls.lifetime_membership_failures,
                "_estates-underage-membership-failures.jsonl": cls.underage_membership_failures,
                "_estates-meeting-date-failures.jsonl": cls.meeting_date_failures,
                "_estates-speaker-membership-failures.jsonl": cls.speaker_membership_failures,
                "_estates-speaker-date-failures.jsonl": cls.speaker_date_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False, default=str) + "\n")


    @_docformat(threshold=_missing_estate_threshold)
    def test_every_person_has_an_estate(self):
        """
        **Guarantee**: No increase beyond the baseline in people without an estate membership.

        Every person_id in person.csv must have at least one row in
        representative_in.csv whose estate_id exists in estate.csv. Count each
        person without such a membership once and collect their ID in
        missing_estate_failures. Fail only when the number of missing estate
        failures exceeds the missing_estate_threshold of -- **{threshold}** --.
        """
        represented = self.memberships.join(self.estates.select("estate_id"), on="estate_id", how="semi")
        missing = (
            self.people.select("person_id")
            .join(represented.select("person_id"), on="person_id", how="anti")
            .sort("person_id")
        )
        for person_id, in missing.iter_rows():
            self.missing_estate_failures.append({"person_id": person_id})
        logger.warning(f"Missing estate memberships: {missing.height} (threshold: {self._missing_estate_threshold})")
        self.assertLessEqual(
            missing.height, self._missing_estate_threshold,
            f"{missing.height} people are not listed in any valid estate; threshold is {self._missing_estate_threshold}",
        )


    @_docformat(threshold=_invalid_reference_threshold)
    def test_memberships_reference_known_estates_and_meetings(self):
        """
        **Guarantee**: No increase beyond the baseline in unknown estate or meeting references.

        Check estate_id and meeting_id in representative_in.csv against
        estate.csv and meeting.csv respectively. Null, blank and unknown IDs
        count as problems. Check each distinct person/estate/meeting combination
        once per reference column and collect problems in invalid_reference_failures.
        Fail only above invalid_reference_threshold of -- **{threshold}** --.
        """
        for column, table in (("estate_id", self.estates), ("meeting_id", self.meetings)):
            invalid = (
                self.memberships.join(table.select(column), on=column, how="anti")
                .select("person_id", "estate_id", "meeting_id")
                .unique().sort("person_id", "estate_id", "meeting_id")
            )
            for person_id, estate_id, meeting_id in invalid.iter_rows():
                self.invalid_reference_failures.append({
                    "person_id": person_id, "estate_id": estate_id,
                    "meeting_id": meeting_id, "column": column,
                })
        count = len(self.invalid_reference_failures)
        logger.warning(f"Unknown estate or meeting references: {count} (threshold: {self._invalid_reference_threshold})")
        self.assertLessEqual(
            count, self._invalid_reference_threshold,
            f"{count} unknown estate or meeting references; threshold is {self._invalid_reference_threshold}",
        )


    @_docformat(threshold=_simultaneous_estate_threshold)
    def test_no_simultaneous_estates(self):
        """
        **Guarantee**: No increase beyond the baseline in overlapping memberships in different estates.

        Compare memberships in representative_in.csv using the inclusive start
        and end dates in meeting.csv. Different estates during the same meeting,
        or meetings sharing even one day, count as conflicts. Memberships in
        the same estate or different estates at separate times are allowed.

        Ignore duplicate memberships and exclude unknown estates/meetings,
        which the reference test checks separately. Collect each conflicting
        pair in simultaneous_estate_failures. Fail only above
        simultaneous_estate_threshold of -- **{threshold}** --.
        """
        memberships = (
            self.memberships.select("person_id", "estate_id", "meeting_id").unique()
            .join(self.estates.select("estate_id"), on="estate_id", how="semi")
            .join(self.meetings.select("meeting_id", "start", "end"), on="meeting_id", how="inner")
        )
        overlapping = (
            memberships.join(memberships, on="person_id", suffix="_other")
            .filter(
                (pl.col("estate_id") < pl.col("estate_id_other"))
                & (pl.col("start") <= pl.col("end_other"))
                & (pl.col("start_other") <= pl.col("end"))
            )
            .select(
                "person_id", "estate_id", "estate_id_other", "meeting_id", "meeting_id_other",
                pl.max_horizontal("start", "start_other").alias("overlap_start"),
                pl.min_horizontal("end", "end_other").alias("overlap_end"),
            )
            .sort("person_id", "estate_id", "estate_id_other", "meeting_id", "meeting_id_other")
        )
        for person_id, estate_id, other_estate, meeting_id, other_meeting, start, end in overlapping.iter_rows():
            self.simultaneous_estate_failures.append({
                "person_id": person_id, "estate_id": estate_id, "estate_id_other": other_estate,
                "meeting_id": meeting_id, "meeting_id_other": other_meeting,
                "overlap_start": start, "overlap_end": end,
            })
        logger.warning(f"Overlapping memberships in different estates: {overlapping.height} (threshold: {self._simultaneous_estate_threshold})")
        self.assertLessEqual(
            overlapping.height, self._simultaneous_estate_threshold,
            f"{overlapping.height} overlapping memberships in different estates; threshold is {self._simultaneous_estate_threshold}",
        )


    @_docformat(threshold=_lifetime_membership_threshold)
    def test_memberships_within_lifetime(self):
        """
        **Guarantee**: No increase beyond the baseline in meetings starting outside a person's lifetime.

        For each distinct person/estate/meeting in representative_in.csv, check
        that the meeting starts neither before birth nor after death. Compare
        using the person's date precision: YYYY, YYYY-MM or YYYY-MM-DD. A missing
        date skips only that boundary; dying during a meeting is allowed.

        Unknown person/meeting references and unparseable dates are checked by
        other tests and skipped here. Collect each conflicting membership once
        in lifetime_membership_failures, checking birth first, then death.
        Fail only above lifetime_membership_threshold of -- **{threshold}** --.
        """
        meeting_start = pl.col("start").dt.strftime("%Y-%m-%d")
        before_birth = (
            pl.col("born_parsed").is_not_null()
            & (meeting_start.str.slice(0, pl.col("born").str.len_chars()) < pl.col("born"))
        )
        after_death = (
            pl.col("dead_parsed").is_not_null()
            & (meeting_start.str.slice(0, pl.col("dead").str.len_chars()) > pl.col("dead"))
        )
        invalid = (
            self.memberships.select("person_id", "estate_id", "meeting_id").unique()
            .join(self.people.select("person_id", "born", "dead", "born_parsed", "dead_parsed"), on="person_id", how="inner")
            .join(self.meetings.select("meeting_id", "start", "end"), on="meeting_id", how="inner")
            .with_columns(
                pl.when(before_birth).then(pl.lit("Meeting started before birth"))
                .when(after_death).then(pl.lit("Meeting started after death"))
                .otherwise(None).alias("reason")
            )
            .filter(pl.col("reason").is_not_null())
            .select("person_id", "estate_id", "meeting_id", "born", "dead", "start", "end", "reason")
            .sort("person_id", "meeting_id", "estate_id")
        )
        for person_id, estate_id, meeting_id, born, dead, start, end, reason in invalid.iter_rows():
            self.lifetime_membership_failures.append({
                "person_id": person_id, "estate_id": estate_id, "meeting_id": meeting_id,
                "born": born, "dead": dead, "meeting_start": start, "meeting_end": end, "reason": reason,
            })
        logger.warning(f"Memberships outside recorded lifetimes: {invalid.height} (threshold: {self._lifetime_membership_threshold})")
        self.assertLessEqual(
            invalid.height, self._lifetime_membership_threshold,
            f"{invalid.height} memberships are outside recorded lifetimes; threshold is {self._lifetime_membership_threshold}",
        )


    @_docformat(threshold=_underage_membership_threshold)
    def test_representatives_at_least_minimum_age(self):
        """
        **Guarantee**: No increase beyond the baseline in memberships starting before minimum_age.

        For each distinct person/estate/meeting in representative_in.csv,
        calculate age at the meeting's start. Use the birthdate's precision:
        subtract one from the year difference if the known month/day of birth
        has not been reached. Year-only birthdates use only the year difference.
        Exactly minimum_age is allowed; lower ages, including negative ages, count.

        Skip people without a birthdate, unparseable birthdates and unknown
        person/meeting references, which other tests check separately. Collect
        each underage membership once in underage_membership_failures.
        Fail only above underage_membership_threshold of -- **{threshold}** --.
        """
        meeting_start = pl.col("start").dt.strftime("%Y-%m-%d").str.slice(0, pl.col("born").str.len_chars())
        before_birthday = meeting_start.str.slice(5) < pl.col("born").str.slice(5)
        invalid = (
            self.memberships.select("person_id", "estate_id", "meeting_id").unique()
            .join(
                self.people.filter(pl.col("born_parsed").is_not_null()).select("person_id", "born", "born_parsed"),
                on="person_id", how="inner",
            )
            .join(self.meetings.select("meeting_id", "start", "end"), on="meeting_id", how="inner")
            .with_columns(
                (pl.col("start").dt.year() - pl.col("born_parsed").dt.year()
                 - before_birthday.cast(pl.Int32)).alias("age")
            )
            .filter(pl.col("age") < self.minimum_age)
            .select("person_id", "estate_id", "meeting_id", "born", "start", "end", "age")
            .sort("person_id", "meeting_id", "estate_id")
        )
        for person_id, estate_id, meeting_id, born, start, end, age in invalid.iter_rows():
            self.underage_membership_failures.append({
                "person_id": person_id, "estate_id": estate_id, "meeting_id": meeting_id,
                "born": born, "meeting_start": start, "meeting_end": end, "age": age,
            })
        logger.warning(f"Memberships before age {self.minimum_age}: {invalid.height} (threshold: {self._underage_membership_threshold})")
        self.assertLessEqual(
            invalid.height, self._underage_membership_threshold,
            f"{invalid.height} memberships started before age {self.minimum_age}; threshold is {self._underage_membership_threshold}",
        )


    @_docformat(threshold=_meeting_date_threshold)
    def test_meeting_dates_are_valid(self):
        """
        **Guarantee**: No increase beyond the baseline in unusable meeting date ranges.

        Every meeting needs real start/end dates in YYYY-MM-DD format, with
        start no later than end. Collect each bad meeting once, preserving the
        recorded strings. Fail only above meeting_date_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.meetings.with_columns(
                pl.when(pl.col("start").is_null() | ~pl.col("start_raw").str.contains(r"^\d{4}-\d{2}-\d{2}$")).then(pl.lit("Missing or invalid meeting start"))
                .when(pl.col("end").is_null() | ~pl.col("end_raw").str.contains(r"^\d{4}-\d{2}-\d{2}$")).then(pl.lit("Missing or invalid meeting end"))
                .when(pl.col("start") > pl.col("end")).then(pl.lit("Meeting ends before it starts"))
                .otherwise(None).alias("reason")
            ).filter(pl.col("reason").is_not_null()).sort("meeting_id")
        )
        for meeting_id, start, end, reason in invalid.select("meeting_id", "start_raw", "end_raw", "reason").iter_rows():
            self.meeting_date_failures.append({"meeting_id": meeting_id, "start": start, "end": end, "reason": reason})
        logger.warning(f"Invalid meeting dates: {invalid.height} (threshold: {self._meeting_date_threshold})")
        self.assertLessEqual(invalid.height, self._meeting_date_threshold, "Invalid meeting dates exceed the threshold")


    @_docformat(threshold=_speaker_membership_threshold)
    def test_speakers_have_matching_memberships(self):
        """
        **Guarantee**: No increase beyond the baseline in speakers without matching estate memberships.

        Every speaker row must reference a known estate and meeting, and its
        person_id/estate_id/meeting_id combination must appear in representative_in.csv.
        Null references count as problems. Collect each speaker row once with
        its first problem. Fail only above speaker_membership_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.speakers.with_row_index("speaker_row", offset=2)
            .join(self.estates.select("estate_id").unique().with_columns(pl.lit(True).alias("_estate_known")), on="estate_id", how="left")
            .join(self.meetings.select("meeting_id").unique().with_columns(pl.lit(True).alias("_meeting_known")), on="meeting_id", how="left")
            .join(self.memberships.select("person_id", "estate_id", "meeting_id").unique().with_columns(pl.lit(True).alias("_membership_known")), on=["person_id", "estate_id", "meeting_id"], how="left")
            .with_columns(
                pl.when(pl.col("_estate_known").is_null()).then(pl.lit("Unknown estate"))
                .when(pl.col("_meeting_known").is_null()).then(pl.lit("Unknown meeting"))
                .when(pl.col("_membership_known").is_null()).then(pl.lit("Speaker has no matching estate membership"))
                .otherwise(None).alias("reason")
            ).filter(pl.col("reason").is_not_null()).sort("speaker_row")
        )
        for row, person_id, estate_id, meeting_id, name, reason in invalid.select("speaker_row", "person_id", "estate_id", "meeting_id", "speaker_name", "reason").iter_rows():
            self.speaker_membership_failures.append({"speaker_row": row, "person_id": person_id, "estate_id": estate_id, "meeting_id": meeting_id, "speaker_name": name, "reason": reason})
        logger.warning(f"Inconsistent speaker memberships: {invalid.height} (threshold: {self._speaker_membership_threshold})")
        self.assertLessEqual(invalid.height, self._speaker_membership_threshold, "Inconsistent speaker memberships exceed the threshold")


    @_docformat(threshold=_speaker_date_threshold)
    def test_speaker_dates_within_meetings(self):
        """
        **Guarantee**: No increase beyond the baseline in unusable or out-of-meeting speaker dates.

        Supplied speaker start/end dates must be valid and fall inside the
        meeting's inclusive dates. If both are supplied, start must not exceed
        end. Compare partial dates at shared precision. Missing term dates are
        allowed; unknown meetings or invalid meeting bounds are checked elsewhere.
        Collect each bad speaker row once. Fail only above speaker_date_threshold of -- **{threshold}** --.
        """
        start_length = pl.col("start").str.len_chars()
        end_length = pl.col("end").str.len_chars()
        meeting_start = pl.col("meeting_start").dt.strftime("%Y-%m-%d")
        meeting_end = pl.col("meeting_end").dt.strftime("%Y-%m-%d")
        precision = pl.min_horizontal(start_length, end_length)
        invalid = (
            self.speakers.with_row_index("speaker_row", offset=2)
            .join(self.meetings.select("meeting_id", pl.col("start").alias("meeting_start"), pl.col("end").alias("meeting_end")), on="meeting_id", how="inner")
            .filter(pl.col("meeting_start").is_not_null() & pl.col("meeting_end").is_not_null() & (pl.col("meeting_start") <= pl.col("meeting_end")))
            .with_columns(
                pl.when(pl.col("start").is_not_null() & pl.col("start_parsed").is_null()).then(pl.lit("Invalid speaker start"))
                .when(pl.col("end").is_not_null() & pl.col("end_parsed").is_null()).then(pl.lit("Invalid speaker end"))
                .when((pl.col("start").str.slice(0, precision) > pl.col("end").str.slice(0, precision))).then(pl.lit("Speaker term ends before it starts"))
                .when((pl.col("start") < meeting_start.str.slice(0, start_length)) | (pl.col("start") > meeting_end.str.slice(0, start_length)))
                .then(pl.lit("Speaker start lies outside meeting"))
                .when((pl.col("end") < meeting_start.str.slice(0, end_length)) | (pl.col("end") > meeting_end.str.slice(0, end_length)))
                .then(pl.lit("Speaker end lies outside meeting"))
                .otherwise(None).alias("reason")
            ).filter(pl.col("reason").is_not_null()).sort("speaker_row")
        )
        for row, person_id, estate_id, meeting_id, name, start, end, meeting_start_date, meeting_end_date, reason in invalid.select("speaker_row", "person_id", "estate_id", "meeting_id", "speaker_name", "start", "end", "meeting_start", "meeting_end", "reason").iter_rows():
            self.speaker_date_failures.append({"speaker_row": row, "person_id": person_id, "estate_id": estate_id, "meeting_id": meeting_id, "speaker_name": name, "start": start, "end": end, "meeting_start": meeting_start_date, "meeting_end": meeting_end_date, "reason": reason})
        logger.warning(f"Invalid speaker dates: {invalid.height} (threshold: {self._speaker_date_threshold})")
        self.assertLessEqual(invalid.height, self._speaker_date_threshold, "Invalid speaker dates exceed the threshold")




if __name__ == '__main__':
    unittest.main()
