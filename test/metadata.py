"""
Check public CSV tables against data/csvw-metadata.json using csvw.
Run from valtiopaivat-persons/. Internal files and directories prefixed with
an underscore are excluded from coverage. Existing schema violations are
reported against a baseline; optional diagnostics are written as JSONL.
"""
from collections import Counter
from csvw import CSVW
from trainerlog import get_logger
import json
import logging
import os
import re
import unittest
import warnings


logger = get_logger(name=__file__.split("/")[-1][:-3])
"""@private"""
def _docformat(**kwargs):
    def decorator(func):
        func.__doc__ = func.__doc__.format(**kwargs)
        return func
    return decorator






class CsvwDiagnostics(logging.Logger):
    """@private"""
    def __init__(self, failures):
        super().__init__("csvw-diagnostics", level=logging.WARNING)
        self.failures = failures
        self.table = None
        self.seen = set()

    def handle(self, record):
        self.add(record.getMessage())

    def add(self, message):
        table, row, column = self.table, None, None
        match = re.match(r"^(.+?\.csv):(\d+)(?::(\d+))?\s", message)
        if match:
            table = os.path.relpath(match[1], "data")
            row = int(match[2])
            column = int(match[3]) if match[3] else None
        key = (table, message)
        if key not in self.seen:
            self.seen.add(key)
            self.failures.append({"csv": table, "row": row, "column": column, "message": message})




class PersonMetadata(unittest.TestCase):
    ""
    _table_coverage_threshold = 0
    _schema_definition_threshold = 0
    _schema_compliance_threshold = 1523

    @classmethod
    def setUpClass(cls):
        """@private"""
        os.makedirs("test/results", exist_ok=True)
        cls.metadata = CSVW("data/csvw-metadata.json", validate=True, strict=False)
        cls.table_coverage_failures = []
        cls.schema_definition_failures = []
        cls.schema_compliance_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, description, failures, threshold in (
            ("table_coverage_threshold", "CSVW table coverage problems",
             cls.table_coverage_failures, cls._table_coverage_threshold),
            ("schema_definition_threshold", "CSVW metadata definition problems",
             cls.schema_definition_failures, cls._schema_definition_threshold),
            ("schema_compliance_threshold", "CSVW schema violations",
             cls.schema_compliance_failures, cls._schema_compliance_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"{description} fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            diagnostics = {
                "_metadata-table-coverage-failures.jsonl": cls.table_coverage_failures,
                "_metadata-schema-definition-failures.jsonl": cls.schema_definition_failures,
                "_metadata-schema-compliance-failures.jsonl": cls.schema_compliance_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False) + "\n")


    @_docformat(threshold=_table_coverage_threshold)
    def test_metadata_covers_every_public_csv(self):
        """
        **Guarantee**: No increase beyond the baseline in missing or repeated table descriptions.

        Every CSV under data/ must have exactly one table description, excluding
        files and directories whose names start with _. Descriptions must refer
        to existing public CSVs. Collect each uncovered file, unexpected table
        or repeated table URL once. Fail only above table_coverage_threshold of -- **{threshold}** --.
        """
        files = set()
        for folder, directories, filenames in os.walk("data"):
            directories[:] = sorted(name for name in directories if not name.startswith("_"))
            for filename in filenames:
                if filename.endswith(".csv") and not filename.startswith("_"):
                    files.add(os.path.relpath(os.path.join(folder, filename), "data"))
        described = Counter(str(table.url) for table in self.metadata.tables)
        for filename in sorted(files - set(described)):
            self.table_coverage_failures.append({"csv": filename, "reason": "CSV has no table description"})
        for filename in sorted(set(described) - files):
            self.table_coverage_failures.append({"csv": filename, "reason": "Table does not reference an existing public CSV"})
        for filename, count in sorted(described.items()):
            if count > 1:
                self.table_coverage_failures.append({"csv": filename, "reason": "Repeated table description", "count": count})
        count = len(self.table_coverage_failures)
        logger.warning(f"CSVW table coverage problems: {count} (threshold: {self._table_coverage_threshold})")
        self.assertLessEqual(count, self._table_coverage_threshold, "CSVW table coverage problems exceed the threshold")


    @_docformat(threshold=_schema_definition_threshold)
    def test_csvw_definitions_are_valid(self):
        """
        **Guarantee**: No increase beyond the baseline in malformed CSVW definitions.

        Collect metadata warnings from csvw and validate the declared foreign-key
        relationships between schemas, including referenced tables and columns.
        Count each distinct validator message once in schema_definition_failures.
        Fail only above schema_definition_threshold of -- **{threshold}** --.
        """
        diagnostics = CsvwDiagnostics(self.schema_definition_failures)
        for warning in self.metadata.warnings:
            diagnostics.add(str(warning.message))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                self.metadata.tablegroup.validate_schema()
            except ValueError as error:
                diagnostics.add(str(error))
        for warning in caught:
            diagnostics.add(str(warning.message))
        count = len(self.schema_definition_failures)
        logger.warning(f"CSVW metadata definition problems: {count} (threshold: {self._schema_definition_threshold})")
        self.assertLessEqual(count, self._schema_definition_threshold, "CSVW metadata definition problems exceed the threshold")


    @_docformat(threshold=_schema_compliance_threshold)
    def test_tables_comply_with_csvw_schema(self):
        """
        **Guarantee**: No increase beyond the baseline in data violating the CSVW schema.

        Use csvw to validate headers, row structure, required values, datatypes
        and their declared formats for every table. Check primary-key uniqueness
        and foreign-key references using the library's table and group validators.
        Optional null foreign keys are allowed; required values are checked during
        row validation. Retain every distinct validator message once, including
        its CSV, row and column where available. Fail only above
        schema_compliance_threshold of -- **{threshold}** --; detailed problems stay in JSONL diagnostics.
        """
        diagnostics = CsvwDiagnostics(self.schema_compliance_failures)
        for table in self.metadata.tables:
            diagnostics.table = str(table.url)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                try:
                    for _ in table.iterdicts(log=diagnostics, strict=True):
                        pass
                    table.check_primary_key(log=diagnostics)
                except (OSError, ValueError) as error:
                    diagnostics.add(str(error))
            for warning in caught:
                diagnostics.add(str(warning.message))
        diagnostics.table = None
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                self.metadata.tablegroup.check_referential_integrity(log=diagnostics, strict=False)
            except (OSError, ValueError) as error:
                diagnostics.add(str(error))
        for warning in caught:
            diagnostics.add(str(warning.message))
        count = len(self.schema_compliance_failures)
        logger.warning(f"CSVW schema violations: {count} (threshold: {self._schema_compliance_threshold})")
        self.assertLessEqual(count, self._schema_compliance_threshold, "CSVW schema violations exceed the threshold")




if __name__ == '__main__':
    unittest.main()
