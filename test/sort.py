"""
Check public table sort orders using test/data/sort-order.json.
Run from valtiopaivat-persons/. Values are compared as strings, with nulls
first and ascending order by default. Rows tied on all sort keys may appear
in any order. Set ENFORCE_SORT_ORDER=true to sort failing tables in
tearDownClass; otherwise the CSV files are unchanged.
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






class PersonSortOrder(unittest.TestCase):
    ""
    _sort_definition_threshold = 0
    _sort_order_threshold = 4

    @staticmethod
    def _sort_options(definition):
        if isinstance(definition, list):
            columns, ascending = definition, True
        elif isinstance(definition, dict) and not set(definition) - {"columns", "ascending"}:
            columns, ascending = definition.get("columns"), definition.get("ascending", True)
        else:
            raise ValueError("Sort definition must be a column list or an object with columns and optional ascending")
        if not isinstance(columns, list) or not columns or not all(isinstance(column, str) for column in columns):
            raise ValueError("Sort columns must be a nonempty list of column names")
        if len(columns) != len(set(columns)):
            raise ValueError("Sort columns must not repeat")
        if isinstance(ascending, bool):
            descending = not ascending
        elif isinstance(ascending, list) and len(ascending) == len(columns) and all(isinstance(value, bool) for value in ascending):
            descending = [not value for value in ascending]
        else:
            raise ValueError("Ascending must be a boolean or one boolean per sort column")
        return columns, ascending, descending

    @classmethod
    def setUpClass(cls):
        """@private"""
        os.makedirs("test/results", exist_ok=True)
        with open("test/data/sort-order.json", encoding="utf-8") as f:
            cls.sort_order = json.load(f)
        with open("data/csvw-metadata.json", encoding="utf-8") as f:
            metadata = json.load(f)
        cls.tables = {
            table["url"]: pl.read_csv(os.path.join("data", table["url"]), infer_schema=False)
            for table in metadata["tables"]
        }
        cls.sort_definition_failures = []
        cls.sort_order_failures = []

    @classmethod
    def tearDownClass(cls):
        """@private"""
        for threshold_name, description, failures, threshold in (
            ("sort_definition_threshold", "Sort definition problems", cls.sort_definition_failures, cls._sort_definition_threshold),
            ("sort_order_threshold", "Unsorted tables", cls.sort_order_failures, cls._sort_order_threshold),
        ):
            if len(failures) < threshold:
                logger.info(
                    f"{description} fell to {len(failures)}; lower {threshold_name} "
                    f"from {threshold} to {len(failures)}."
                )
        if os.environ.get("WRITE_UNITTEST_DIAGNOSTICS", "").strip().lower() == "true":
            logger.info("Writing test diagnostics.")
            diagnostics = {
                "_sort-definition-failures.jsonl": cls.sort_definition_failures,
                "_sort-order-failures.jsonl": cls.sort_order_failures,
            }
            for filename, failures in diagnostics.items():
                with open(f"test/results/{filename}", "w", encoding="utf-8") as f:
                    for failure in failures:
                        f.write(json.dumps(failure, ensure_ascii=False) + "\n")
        if cls.sort_order_failures and os.environ.get("ENFORCE_SORT_ORDER", "").strip().lower() == "true":
            for failure in cls.sort_order_failures:
                filename = failure["csv"]
                columns, _, descending = cls._sort_options(cls.sort_order[filename])
                table = cls.tables[filename].sort(columns, descending=descending, nulls_last=False, maintain_order=True)
                table.write_csv(os.path.join("data", filename))
                cls.tables[filename] = table
                logger.info(f"Sorted {filename} by {', '.join(columns)}.")


    @_docformat(threshold=_sort_definition_threshold)
    def test_every_table_has_a_valid_sort_definition(self):
        """
        **Guarantee**: No increase beyond the baseline in missing or unusable sort definitions.

        Every table referenced by csvw-metadata.json needs a sort definition,
        and every definition must name a referenced table and existing columns.
        Accept a column list or an object containing columns and ascending.
        Ascending defaults to true; a boolean list sets individual directions.
        Collect each missing, unexpected or invalid definition once and fail
        only above sort_definition_threshold of -- **{threshold}** --.
        """
        for filename in sorted(set(self.tables) - set(self.sort_order)):
            self.sort_definition_failures.append({"csv": filename, "reason": "Table has no sort definition"})
        for filename in sorted(set(self.sort_order) - set(self.tables)):
            self.sort_definition_failures.append({"csv": filename, "reason": "Sort definition names a table absent from CSVW metadata"})
        for filename in sorted(set(self.tables) & set(self.sort_order)):
            try:
                columns, _, _ = self._sort_options(self.sort_order[filename])
                missing = sorted(set(columns) - set(self.tables[filename].columns))
                if missing:
                    raise ValueError(f"Unknown sort columns: {', '.join(missing)}")
            except ValueError as error:
                self.sort_definition_failures.append({"csv": filename, "reason": str(error)})
        count = len(self.sort_definition_failures)
        logger.warning(f"Sort definition problems: {count} (threshold: {self._sort_definition_threshold})")
        self.assertLessEqual(count, self._sort_definition_threshold, "Sort definition problems exceed the threshold")


    @_docformat(threshold=_sort_order_threshold)
    def test_tables_follow_configured_sort_order(self):
        """
        **Guarantee**: No increase beyond the baseline in tables whose rows are out of order.

        Compare each table's sort-key columns with a sorted copy, using string
        comparisons, configured directions and nulls first. Ignore other columns
        so ties do not cause failures. Missing or invalid definitions are checked
        separately. Count each unsorted table once and record its misplaced-row
        count, first misplaced CSV row and actual/expected sort-key values.
        Fail only above sort_order_threshold of -- **{threshold}** --. When ENFORCE_SORT_ORDER=true,
        tearDownClass sorts the failing tables after recording diagnostics.
        """
        for filename in sorted(set(self.tables) & set(self.sort_order)):
            try:
                columns, ascending, descending = self._sort_options(self.sort_order[filename])
            except ValueError:
                continue
            if not set(columns) <= set(self.tables[filename].columns):
                continue
            keys = self.tables[filename].select(columns)
            expected = keys.sort(columns, descending=descending, nulls_last=False, maintain_order=True)
            if keys.equals(expected):
                continue
            comparison = keys.with_row_index("_csv_row", offset=2).hstack(
                expected.rename({column: f"_expected_{column}" for column in columns})
            )
            misplaced = comparison.filter(pl.any_horizontal(
                ~pl.col(column).eq_missing(pl.col(f"_expected_{column}")) for column in columns
            ))
            for row in misplaced.head(1).iter_rows(named=True):
                self.sort_order_failures.append({
                    "csv": filename, "columns": columns, "ascending": ascending,
                    "misplaced_rows": misplaced.height, "first_misplaced_row": row["_csv_row"],
                    "actual": {column: row[column] for column in columns},
                    "expected": {column: row[f"_expected_{column}"] for column in columns},
                })
        count = len(self.sort_order_failures)
        logger.warning(f"Unsorted tables: {count} (threshold: {self._sort_order_threshold})")
        self.assertLessEqual(count, self._sort_order_threshold, "Unsorted tables exceed the threshold")




if __name__ == '__main__':
    unittest.main()
