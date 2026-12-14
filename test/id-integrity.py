"""
Check person IDs in every CSV under data/ against person.csv.
CSV filenames starting with _ are temporary or uncommitted and skipped.
Empty IDs are unassigned and skipped. Run from valtiopaivat-persons/.
Also check coverage and person ID references in names, sources, wiki identifiers and speakers.
Check primary keys, field-level provenance and agreement between identifier tables.
"""
from glob import glob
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






class PersonIdIntegrity(unittest.TestCase):
    ""
    _missing_person_id_threshold = 0
    _missing_name_threshold = 1
    _invalid_name_reference_threshold = 0
    _missing_source_threshold = 0
    _invalid_source_reference_threshold = 0
    _missing_wiki_id_threshold = 923
    _invalid_wiki_id_reference_threshold = 0
    _missing_wikipedia_url_threshold = 576
    _invalid_wikipedia_url_reference_threshold = 0
    _invalid_speaker_reference_threshold = 5
    _invalid_external_identifier_reference_threshold = 0
    _primary_key_threshold = 0
    _missing_field_source_threshold = 0
    _invalid_source_target_threshold = 0
    _shared_wikidata_id_threshold = 0
    _external_identifier_consistency_threshold = 359

    @staticmethod
    def _read_person_ids(path):
        # Inspect only the header when detecting the delimiter. Unrelated source
        # CSVs may contain irregular rows and do not need to be parsed.
        with open(path, newline="", encoding="utf-8-sig") as f:
            header = f.readline()
        if not header:
            return None
        for separator in (",", ";", "\t"):
            columns = pl.read_csv(header.encode("utf-8"), separator=separator, infer_schema=False).columns
            if "person_id" in columns:
                return pl.read_csv(path, separator=separator, infer_schema=False, columns=["person_id"])
        return None

    @staticmethod
    def _wikipedia_url(column):
        return (
            pl.when(pl.col(column).str.starts_with("//")).then(pl.concat_str(pl.lit("https:"), pl.col(column)))
            .when(pl.col(column).str.starts_with("/")).then(pl.concat_str(pl.lit("https://fi.wikipedia.org"), pl.col(column)))
            .otherwise(pl.col(column))
        )

    @classmethod
    def setUpClass(cls):
        """@private"""
        os.makedirs("test/results", exist_ok=True)
        cls.person = pl.read_csv("data/person.csv", infer_schema=False)
        cls.people = cls.person.select("person_id")
        cls.estates = pl.read_csv("data/estate.csv", infer_schema=False)
        cls.meetings = pl.read_csv("data/meeting.csv", infer_schema=False)
        cls.source_tables = {
            os.path.splitext(os.path.basename(path))[0]: pl.read_csv(path, infer_schema=False)
            for path in sorted(glob("data/*.csv")) if not os.path.basename(path).startswith("_")
        }
        cls.names = pl.read_csv("data/name.csv", infer_schema=False)
        cls.sources = pl.read_csv("data/sources.csv", infer_schema=False)
        cls.wiki_id_map = pl.read_csv("data/wiki-id-map.csv", infer_schema=False)
        cls.wikipedia_urls = pl.read_csv("data/wikipedia-url.csv", infer_schema=False).rename({"swerik_person_id": "person_id"})
        cls.speakers = pl.read_csv("data/speaker.csv", infer_schema=False)
        cls.external_identifiers = pl.read_csv("data/external-identifiers.csv", infer_schema=False)
        cls.missing_person_id_failures = []
        cls.missing_name_failures = []
        cls.invalid_name_reference_failures = []
        cls.missing_source_failures = []
        cls.invalid_source_reference_failures = []
        cls.missing_wiki_id_failures = []
        cls.invalid_wiki_id_reference_failures = []
        cls.missing_wikipedia_url_failures = []
        cls.invalid_wikipedia_url_reference_failures = []
        cls.invalid_speaker_reference_failures = []
        cls.invalid_external_identifier_reference_failures = []
        cls.primary_key_failures = []
        cls.missing_field_source_failures = []
        cls.invalid_source_target_failures = []
        cls.shared_wikidata_id_failures = []
        cls.external_identifier_consistency_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, description, failures, threshold in (
            ("missing_person_id_threshold", "Missing person ID references",
             cls.missing_person_id_failures, cls._missing_person_id_threshold),
            ("missing_name_threshold", "People without names", cls.missing_name_failures, cls._missing_name_threshold),
            ("invalid_name_reference_threshold", "Names with invalid person IDs",
             cls.invalid_name_reference_failures, cls._invalid_name_reference_threshold),
            ("missing_source_threshold", "People without sources", cls.missing_source_failures, cls._missing_source_threshold),
            ("invalid_source_reference_threshold", "Source rows with invalid person IDs",
             cls.invalid_source_reference_failures, cls._invalid_source_reference_threshold),
            ("missing_wiki_id_threshold", "People without Wikidata IDs", cls.missing_wiki_id_failures, cls._missing_wiki_id_threshold),
            ("invalid_wiki_id_reference_threshold", "Wikidata mappings with invalid person IDs",
             cls.invalid_wiki_id_reference_failures, cls._invalid_wiki_id_reference_threshold),
            ("missing_wikipedia_url_threshold", "People without Wikipedia URLs",
             cls.missing_wikipedia_url_failures, cls._missing_wikipedia_url_threshold),
            ("invalid_wikipedia_url_reference_threshold", "Wikipedia URLs with invalid person IDs",
             cls.invalid_wikipedia_url_reference_failures, cls._invalid_wikipedia_url_reference_threshold),
            ("invalid_speaker_reference_threshold", "Speaker rows with invalid person IDs",
             cls.invalid_speaker_reference_failures, cls._invalid_speaker_reference_threshold),
            ("invalid_external_identifier_reference_threshold", "External identifiers with invalid person IDs",
             cls.invalid_external_identifier_reference_failures, cls._invalid_external_identifier_reference_threshold),
            ("primary_key_threshold", "Invalid primary keys", cls.primary_key_failures, cls._primary_key_threshold),
            ("missing_field_source_threshold", "Person fields without sources", cls.missing_field_source_failures, cls._missing_field_source_threshold),
            ("invalid_source_target_threshold", "Invalid source targets", cls.invalid_source_target_failures, cls._invalid_source_target_threshold),
            ("shared_wikidata_id_threshold", "Wikidata IDs shared by people", cls.shared_wikidata_id_failures, cls._shared_wikidata_id_threshold),
            ("external_identifier_consistency_threshold", "Inconsistent external identifiers",
             cls.external_identifier_consistency_failures, cls._external_identifier_consistency_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"{description} fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            os.makedirs("test/results", exist_ok=True)
            diagnostics = {
                "_id-integrity-missing-person-id-failures.jsonl": cls.missing_person_id_failures,
                "_id-integrity-missing-name-failures.jsonl": cls.missing_name_failures,
                "_id-integrity-invalid-name-reference-failures.jsonl": cls.invalid_name_reference_failures,
                "_id-integrity-missing-source-failures.jsonl": cls.missing_source_failures,
                "_id-integrity-invalid-source-reference-failures.jsonl": cls.invalid_source_reference_failures,
                "_id-integrity-missing-wiki-id-failures.jsonl": cls.missing_wiki_id_failures,
                "_id-integrity-invalid-wiki-id-reference-failures.jsonl": cls.invalid_wiki_id_reference_failures,
                "_id-integrity-missing-wikipedia-url-failures.jsonl": cls.missing_wikipedia_url_failures,
                "_id-integrity-invalid-wikipedia-url-reference-failures.jsonl": cls.invalid_wikipedia_url_reference_failures,
                "_id-integrity-invalid-speaker-reference-failures.jsonl": cls.invalid_speaker_reference_failures,
                "_id-integrity-invalid-external-identifier-reference-failures.jsonl": cls.invalid_external_identifier_reference_failures,
                "_id-integrity-primary-key-failures.jsonl": cls.primary_key_failures,
                "_id-integrity-missing-field-source-failures.jsonl": cls.missing_field_source_failures,
                "_id-integrity-invalid-source-target-failures.jsonl": cls.invalid_source_target_failures,
                "_id-integrity-shared-wikidata-id-failures.jsonl": cls.shared_wikidata_id_failures,
                "_id-integrity-external-identifier-consistency-failures.jsonl": cls.external_identifier_consistency_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False) + "\n")


    @_docformat(threshold=_missing_person_id_threshold)
    def test_person_ids_exist(self):
        """
        **Guarantee**: No increase beyond the baseline in references to absent people.

        Recursively check CSVs under data/ with a person_id column, excluding
        person.csv and filenames starting with _. Non-null, non-blank IDs must
        occur in person.csv. Do not normalize non-blank IDs before comparison.
        Collect each absent ID once per CSV, even if it appears in several rows;
        the same ID in two CSVs counts as two problems. CSVs without person_id
        are skipped. Fail only above missing_person_id_threshold of -- **{threshold}** --.
        """
        paths = sorted(glob("data/**/*.csv", recursive=True))
        for path in paths:
            if path == "data/person.csv" or os.path.basename(path).startswith("_"):
                continue
            person_ids = self._read_person_ids(path)
            if person_ids is None:
                continue
            missing = (
                person_ids.filter(
                    pl.col("person_id").is_not_null() & (pl.col("person_id").str.strip_chars() != "")
                )
                .unique()
                .join(self.people, on="person_id", how="anti")
                .sort("person_id")
            )
            for person_id, in missing.iter_rows():
                self.missing_person_id_failures.append({
                    "csv": os.path.relpath(path, "data"), "person_id": person_id,
                })
        missing_count = len(self.missing_person_id_failures)
        logger.warning(f"Missing person ID references: {missing_count} (threshold: {self._missing_person_id_threshold})")
        self.assertLessEqual(
            missing_count, self._missing_person_id_threshold,
            f"{missing_count} person ID references are absent from person.csv; threshold is {self._missing_person_id_threshold}",
        )


    @_docformat(threshold=_missing_name_threshold)
    def test_every_person_has_a_name(self):
        """
        **Guarantee**: No increase beyond the baseline in people without a recorded name.

        Every person_id in person.csv must have at least one row in name.csv
        whose name is neither null nor whitespace-only. Count each person
        without such a name once, regardless of how many empty name rows exist.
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


    @_docformat(threshold=_invalid_name_reference_threshold)
    def test_names_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in names without a valid person ID.

        Every row in name.csv must reference a person_id present in person.csv.
        Null, blank and unknown IDs count as problems, including for rows whose
        name is empty. Preserve IDs exactly as recorded and collect each name
        row separately. Fail only above invalid_name_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.names.join(self.people, on="person_id", how="anti")
            .select("person_id", "name")
            .sort("person_id", "name")
        )
        for person_id, name in invalid.iter_rows():
            self.invalid_name_reference_failures.append({"person_id": person_id, "name": name})
        logger.warning(f"Names with invalid person IDs: {invalid.height} (threshold: {self._invalid_name_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_name_reference_threshold,
            f"{invalid.height} names reference invalid person IDs; threshold is {self._invalid_name_reference_threshold}",
        )


    @_docformat(threshold=_missing_source_threshold)
    def test_every_person_has_a_source(self):
        """
        **Guarantee**: No increase beyond the baseline in people without a source row.

        Every person_id in person.csv must appear in at least one row of
        sources.csv, regardless of which table or column that row documents.
        Count each person without a source once. Fail only above
        missing_source_threshold of -- **{threshold}** --.
        """
        missing = (
            self.people.join(self.sources.select("person_id"), on="person_id", how="anti")
            .sort("person_id")
        )
        for person_id, in missing.iter_rows():
            self.missing_source_failures.append({"person_id": person_id})
        logger.warning(f"People without sources: {missing.height} (threshold: {self._missing_source_threshold})")
        self.assertLessEqual(
            missing.height, self._missing_source_threshold,
            f"{missing.height} people have no source row; threshold is {self._missing_source_threshold}",
        )


    @_docformat(threshold=_invalid_source_reference_threshold)
    def test_sources_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in source rows without a valid person ID.

        Every row in sources.csv must reference a person_id present in
        person.csv. Null, blank and unknown IDs count as problems. Preserve
        IDs exactly as recorded and collect each source row separately,
        including all its fields. Fail only above invalid_source_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.sources.join(self.people, on="person_id", how="anti")
            .select("csv", "person_id", "column", "source", "page")
            .sort("person_id", "csv", "column", "source", "page")
        )
        for table, person_id, column, source, page in invalid.iter_rows():
            self.invalid_source_reference_failures.append({
                "csv": table, "person_id": person_id, "column": column, "source": source, "page": page,
            })
        logger.warning(f"Source rows with invalid person IDs: {invalid.height} (threshold: {self._invalid_source_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_source_reference_threshold,
            f"{invalid.height} source rows reference invalid person IDs; threshold is {self._invalid_source_reference_threshold}",
        )


    @_docformat(threshold=_missing_wiki_id_threshold)
    def test_every_person_has_a_wiki_id(self):
        """
        **Guarantee**: No increase beyond the baseline in people without a Wikidata ID.

        Every person_id in person.csv must have at least one row in wiki-id-map.csv
        with a non-null, non-blank wiki_id. Count each person without such a
        mapping once. Fail only above missing_wiki_id_threshold of -- **{threshold}** --.
        """
        mapped = self.wiki_id_map.filter(pl.col("wiki_id").is_not_null() & (pl.col("wiki_id").str.strip_chars() != ""))
        missing = (
            self.people.join(mapped.select("person_id"), on="person_id", how="anti")
            .sort("person_id")
        )
        for person_id, in missing.iter_rows():
            self.missing_wiki_id_failures.append({"person_id": person_id})
        logger.warning(f"People without Wikidata IDs: {missing.height} (threshold: {self._missing_wiki_id_threshold})")
        self.assertLessEqual(
            missing.height, self._missing_wiki_id_threshold,
            f"{missing.height} people have no Wikidata ID; threshold is {self._missing_wiki_id_threshold}",
        )


    @_docformat(threshold=_invalid_wiki_id_reference_threshold)
    def test_wiki_ids_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in Wikidata mappings without a valid person ID.

        Every row in wiki-id-map.csv must reference a person_id in person.csv.
        Null, blank and unknown IDs count as problems, even if wiki_id is empty.
        Collect each mapping row separately, preserving recorded values.
        Fail only above invalid_wiki_id_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.wiki_id_map.join(self.people, on="person_id", how="anti")
            .select("person_id", "wiki_id")
            .sort("person_id", "wiki_id")
        )
        for person_id, wiki_id in invalid.iter_rows():
            self.invalid_wiki_id_reference_failures.append({"person_id": person_id, "wiki_id": wiki_id})
        logger.warning(f"Wikidata mappings with invalid person IDs: {invalid.height} (threshold: {self._invalid_wiki_id_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_wiki_id_reference_threshold,
            f"{invalid.height} Wikidata mappings reference invalid person IDs; threshold is {self._invalid_wiki_id_reference_threshold}",
        )


    @_docformat(threshold=_missing_wikipedia_url_threshold)
    def test_every_person_has_a_wikipedia_url(self):
        """
        **Guarantee**: No increase beyond the baseline in people without a Wikipedia URL.

        Every person_id in person.csv must have a non-null, non-blank
        wikipedia_url in wikipedia-url.csv. Its swerik_person_id column is
        loaded as person_id. Count each person without a URL once.
        Fail only above missing_wikipedia_url_threshold of -- **{threshold}** --.
        """
        linked = self.wikipedia_urls.filter(pl.col("wikipedia_url").is_not_null() & (pl.col("wikipedia_url").str.strip_chars() != ""))
        missing = (
            self.people.join(linked.select("person_id"), on="person_id", how="anti")
            .sort("person_id")
        )
        for person_id, in missing.iter_rows():
            self.missing_wikipedia_url_failures.append({"person_id": person_id})
        logger.warning(f"People without Wikipedia URLs: {missing.height} (threshold: {self._missing_wikipedia_url_threshold})")
        self.assertLessEqual(
            missing.height, self._missing_wikipedia_url_threshold,
            f"{missing.height} people have no Wikipedia URL; threshold is {self._missing_wikipedia_url_threshold}",
        )


    @_docformat(threshold=_invalid_wikipedia_url_reference_threshold)
    def test_wikipedia_urls_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in Wikipedia URLs without a valid person ID.

        Every row in wikipedia-url.csv must have a swerik_person_id present
        in person.csv, loaded and reported as person_id. Null, blank and unknown
        IDs count as problems, even when the URL is empty. Collect each row
        separately. Fail only above invalid_wikipedia_url_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.wikipedia_urls.join(self.people, on="person_id", how="anti")
            .select("person_id", "wikipedia_url")
            .sort("person_id", "wikipedia_url")
        )
        for person_id, url in invalid.iter_rows():
            self.invalid_wikipedia_url_reference_failures.append({"person_id": person_id, "wikipedia_url": url})
        logger.warning(f"Wikipedia URLs with invalid person IDs: {invalid.height} (threshold: {self._invalid_wikipedia_url_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_wikipedia_url_reference_threshold,
            f"{invalid.height} Wikipedia URLs reference invalid person IDs; threshold is {self._invalid_wikipedia_url_reference_threshold}",
        )


    @_docformat(threshold=_invalid_speaker_reference_threshold)
    def test_speakers_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in speaker rows without a valid person ID.

        Every row in speaker.csv must reference a person_id present in
        person.csv. Null, blank and unknown IDs count as problems. Preserve
        recorded IDs and collect each speaker row separately, including its
        estate, meeting, name and dates. Fail only above invalid_speaker_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.speakers.join(self.people, on="person_id", how="anti")
            .select("person_id", "speaker_name", "estate_id", "meeting_id", "start", "end")
            .sort("person_id", "meeting_id", "estate_id", "speaker_name", "start", "end")
        )
        for person_id, speaker_name, estate_id, meeting_id, start, end in invalid.iter_rows():
            self.invalid_speaker_reference_failures.append({
                "person_id": person_id, "speaker_name": speaker_name, "estate_id": estate_id,
                "meeting_id": meeting_id, "start": start, "end": end,
            })
        logger.warning(f"Speaker rows with invalid person IDs: {invalid.height} (threshold: {self._invalid_speaker_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_speaker_reference_threshold,
            f"{invalid.height} speaker rows reference invalid person IDs; threshold is {self._invalid_speaker_reference_threshold}",
        )


    @_docformat(threshold=_invalid_external_identifier_reference_threshold)
    def test_external_identifiers_reference_known_people(self):
        """
        **Guarantee**: No increase beyond the baseline in external identifiers without a valid person ID.

        Every row in external-identifiers.csv must reference a person_id present
        in person.csv. Null, blank and unknown IDs count as problems, regardless
        of external_id or authority. Preserve recorded values and collect each
        row separately. Fail only above invalid_external_identifier_reference_threshold of -- **{threshold}** --.
        """
        invalid = (
            self.external_identifiers.join(self.people, on="person_id", how="anti")
            .select("person_id", "external_id", "authority")
            .sort("person_id", "authority", "external_id")
        )
        for person_id, external_id, authority in invalid.iter_rows():
            self.invalid_external_identifier_reference_failures.append({
                "person_id": person_id, "external_id": external_id, "authority": authority,
            })
        logger.warning(f"External identifiers with invalid person IDs: {invalid.height} (threshold: {self._invalid_external_identifier_reference_threshold})")
        self.assertLessEqual(
            invalid.height, self._invalid_external_identifier_reference_threshold,
            f"{invalid.height} external identifiers reference invalid person IDs; threshold is {self._invalid_external_identifier_reference_threshold}",
        )


    @_docformat(threshold=_primary_key_threshold)
    def test_primary_keys_are_non_blank_and_unique(self):
        """
        **Guarantee**: No increase beyond the baseline in unusable primary keys.

        Check person_id, estate_id and meeting_id in their respective tables.
        Null, whitespace-only and repeated keys are problems. Count each bad
        key group once and record its row count. Fail only above primary_key_threshold of -- **{threshold}** --.
        """
        for table_name, table, column in (
            ("person", self.person, "person_id"), ("estate", self.estates, "estate_id"),
            ("meeting", self.meetings, "meeting_id"),
        ):
            invalid = (
                table.group_by(column).len(name="rows")
                .with_columns(
                    pl.when(pl.col(column).is_null() | (pl.col(column).str.strip_chars() == ""))
                    .then(pl.lit("Null or blank primary key"))
                    .when(pl.col("rows") > 1).then(pl.lit("Duplicate primary key"))
                    .otherwise(None).alias("reason")
                )
                .filter(pl.col("reason").is_not_null()).sort(column)
            )
            for value, rows, reason in invalid.select(column, "rows", "reason").iter_rows():
                self.primary_key_failures.append({"csv": table_name, "column": column, "value": value, "rows": rows, "reason": reason})
        count = len(self.primary_key_failures)
        logger.warning(f"Invalid primary keys: {count} (threshold: {self._primary_key_threshold})")
        self.assertLessEqual(count, self._primary_key_threshold, "Invalid or repeated primary keys exceed the threshold")


    @_docformat(threshold=_missing_field_source_threshold)
    def test_person_fields_have_sources(self):
        """
        **Guarantee**: No increase beyond the baseline in populated person fields without provenance.

        Every non-null, non-blank cell in person.csv, including person_id, must
        have a sources.csv row with csv=person, the same person_id and column,
        and a non-blank source. Count each unsupported cell once, regardless of
        repeated citations. Fail only above missing_field_source_threshold of -- **{threshold}** --.
        """
        fields = self.person.unpivot(index="person_id", variable_name="column", value_name="value")
        keys = self.person.select("person_id", pl.lit("person_id").alias("column"), pl.col("person_id").alias("value"))
        populated = pl.concat([fields, keys]).filter(pl.col("value").is_not_null() & (pl.col("value").str.strip_chars() != ""))
        citations = self.sources.filter(
            (pl.col("csv") == "person") & pl.col("source").is_not_null() & (pl.col("source").str.strip_chars() != "")
        )
        missing = populated.join(citations.select("person_id", "column").unique(), on=["person_id", "column"], how="anti").sort("person_id", "column")
        for person_id, column, value in missing.select("person_id", "column", "value").iter_rows():
            self.missing_field_source_failures.append({"csv": "person", "person_id": person_id, "column": column, "value": value})
        logger.warning(f"Person fields without sources: {missing.height} (threshold: {self._missing_field_source_threshold})")
        self.assertLessEqual(missing.height, self._missing_field_source_threshold, "Populated person fields without sources exceed the threshold")


    @_docformat(threshold=_invalid_source_target_threshold)
    def test_sources_identify_populated_fields(self):
        """
        **Guarantee**: No increase beyond the baseline in citations to absent or empty data.

        Each sources.csv row must name an existing top-level data CSV, an
        existing column and a person row with a non-null, non-blank value in
        that column. Target tables may use person_id or legacy swerik_person_id.
        The source itself must be non-blank. Collect each bad
        citation separately, with its CSV record number (header is record 1).
        Fail only above invalid_source_target_threshold of -- **{threshold}** --.
        """
        for (table_name, column), group in self.sources.with_row_index("source_row", offset=2).partition_by(["csv", "column"], as_dict=True).items():
            target = self.source_tables.get(table_name)
            if target is None:
                invalid = group.with_columns(pl.lit("Unknown target CSV").alias("reason"))
            elif column not in target.columns or not ({"person_id", "swerik_person_id"} & set(target.columns)):
                invalid = group.with_columns(pl.lit("Unknown column or target CSV lacks person_id").alias("reason"))
            else:
                populated = (
                    target.select(pl.col("person_id" if "person_id" in target.columns else "swerik_person_id").alias("person_id"), pl.col(column).alias("_value"))
                    .filter(pl.col("_value").is_not_null() & (pl.col("_value").str.strip_chars() != ""))
                    .select("person_id").unique().with_columns(pl.lit(True).alias("_target_exists"))
                )
                invalid = (
                    group.join(populated, on="person_id", how="left")
                    .with_columns(
                        pl.when(pl.col("source").is_null() | (pl.col("source").str.strip_chars() == ""))
                        .then(pl.lit("Missing source"))
                        .when(pl.col("_target_exists").is_null()).then(pl.lit("Target person/field is absent or empty"))
                        .otherwise(None).alias("reason")
                    ).filter(pl.col("reason").is_not_null())
                )
            for row_number, table, person_id, field, source, page, reason in invalid.select("source_row", "csv", "person_id", "column", "source", "page", "reason").sort("source_row").iter_rows():
                self.invalid_source_target_failures.append({"source_row": row_number, "csv": table, "person_id": person_id, "column": field, "source": source, "page": page, "reason": reason})
        self.invalid_source_target_failures.sort(key=lambda row: row["source_row"])
        count = len(self.invalid_source_target_failures)
        logger.warning(f"Invalid source targets: {count} (threshold: {self._invalid_source_target_threshold})")
        self.assertLessEqual(count, self._invalid_source_target_threshold, "Invalid source targets exceed the threshold")


    @_docformat(threshold=_shared_wikidata_id_threshold)
    def test_wikidata_ids_belong_to_one_person(self):
        """
        **Guarantee**: No increase beyond the baseline in Wikidata IDs assigned to several people.

        Combine wiki-id-map.csv with WikiData entries in external-identifiers.csv.
        Ignore unassigned IDs and duplicate pairs. Count each Wikidata ID linked
        to multiple distinct person IDs once. Fail only above shared_wikidata_id_threshold of -- **{threshold}** --.
        """
        pairs = pl.concat([
            self.wiki_id_map.select("person_id", pl.col("wiki_id").alias("external_id")),
            self.external_identifiers.filter(pl.col("authority").str.to_lowercase() == "wikidata").select("person_id", "external_id"),
        ]).filter(
            pl.col("person_id").is_not_null() & (pl.col("person_id").str.strip_chars() != "")
            & pl.col("external_id").is_not_null() & (pl.col("external_id").str.strip_chars() != "")
        ).unique()
        shared = pairs.group_by("external_id").agg(pl.col("person_id").unique().sort().alias("person_ids")).filter(pl.col("person_ids").list.len() > 1).sort("external_id")
        for external_id, person_ids in shared.iter_rows():
            self.shared_wikidata_id_failures.append({"external_id": external_id, "person_ids": person_ids})
        logger.warning(f"Wikidata IDs shared by people: {shared.height} (threshold: {self._shared_wikidata_id_threshold})")
        self.assertLessEqual(shared.height, self._shared_wikidata_id_threshold, "Wikidata IDs shared by people exceed the threshold")


    @_docformat(threshold=_external_identifier_consistency_threshold)
    def test_external_identifiers_match_wiki_tables(self):
        """
        **Guarantee**: No increase beyond the baseline in disagreements between identifier tables.

        Compare person/identifier pairs in both directions for wiki-id-map.csv,
        wikipedia-url.csv and the corresponding authorities in external-identifiers.csv.
        Expand relative Finnish Wikipedia URLs before comparison. Multiple URLs
        per person are allowed; duplicate pairs and blank identifiers are ignored.
        Count each pair absent from one table once. Fail only above external_identifier_consistency_threshold of -- **{threshold}** --.
        """
        for authority, filename, legacy in (
            ("WikiData", "wiki-id-map.csv", self.wiki_id_map.select("person_id", pl.col("wiki_id").alias("external_id"))),
            ("Wikipedia", "wikipedia-url.csv", self.wikipedia_urls.select("person_id", self._wikipedia_url("wikipedia_url").alias("external_id"))),
        ):
            external = self.external_identifiers.filter(pl.col("authority").str.to_lowercase() == authority.lower()).select("person_id", "external_id")
            if authority == "Wikipedia":
                external = external.with_columns(self._wikipedia_url("external_id").alias("external_id"))
            legacy = legacy.filter(pl.col("external_id").is_not_null() & (pl.col("external_id").str.strip_chars() != "")).unique()
            external = external.filter(pl.col("external_id").is_not_null() & (pl.col("external_id").str.strip_chars() != "")).unique()
            for left, right, missing_from in ((legacy, external, "external-identifiers.csv"), (external, legacy, filename)):
                missing = left.join(right, on=["person_id", "external_id"], how="anti").sort("person_id", "external_id")
                for person_id, external_id in missing.iter_rows():
                    self.external_identifier_consistency_failures.append({"person_id": person_id, "external_id": external_id, "authority": authority, "missing_from": missing_from})
        count = len(self.external_identifier_consistency_failures)
        logger.warning(f"Inconsistent external identifiers: {count} (threshold: {self._external_identifier_consistency_threshold})")
        self.assertLessEqual(count, self._external_identifier_consistency_threshold, "Inconsistent external identifiers exceed the threshold")




if __name__ == '__main__':
    unittest.main()
