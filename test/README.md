# Data integrity tests

These tests check the person dataset's dates, names, identifiers, estate memberships, source references, CSVW schema and table sort order. Tests with known data problems use thresholds and fail when the number of problems exceeds the baseline. They report counts and suggest lowering thresholds when the data improves.

Run tests from `valtiopaivat-persons/`, for example with `python -m unittest test.estates`. Set `WRITE_UNITTEST_DIAGNOSTICS=true` to write JSONL diagnostics under `test/results/`. Files prefixed with an underscore are internal or temporary.

## birthdates.py

Check birth and death dates in person.csv. Run from valtiopaivat-persons/.
When both dates are present, death must be later at their shared precision.
Dates may contain a year, a year and month, or a full date.
Failure counts must not exceed the configured thresholds.

## estates.py

Check estate membership for every person. Run from `valtiopaivat-persons/`.
Memberships come from representative_in.csv; meeting.csv supplies inclusive
date ranges. Different estates are allowed during non-overlapping meetings.

## id-integrity.py

Check person IDs in every CSV under data/ against person.csv.
CSV filenames starting with _ are temporary or uncommitted and skipped.
Empty IDs are unassigned and skipped. Run from valtiopaivat-persons/.
Also check coverage and person ID references in names, sources, wiki identifiers and speakers.
Check primary keys, field-level provenance and agreement between identifier tables.

## metadata.py

Check public CSV tables against data/csvw-metadata.json using csvw.
Run from valtiopaivat-persons/. Internal files and directories prefixed with
an underscore are excluded from coverage. Existing schema violations are
reported against a baseline; optional diagnostics are written as JSONL.

## names.py

Check name coverage and primary names for every person in person.csv.
Run from valtiopaivat-persons/. Failure counts must not exceed the
configured thresholds; optional diagnostics are written as JSONL.

## sort.py

Check public table sort orders using test/data/sort-order.json.
Run from valtiopaivat-persons/. Values are compared as strings, with nulls
first and ascending order by default. Rows tied on all sort keys may appear
in any order. Set ENFORCE_SORT_ORDER=true to sort failing tables in
tearDownClass; otherwise the CSV files are unchanged.
