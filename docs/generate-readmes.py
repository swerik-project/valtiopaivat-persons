"""Generate data and test READMEs. Run from valtiopaivat-persons/."""
import ast
from glob import glob
import json
import os


def _table_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def generate_data_readme():
    """Describe the dataset, tables and columns using the CSVW metadata."""
    with open("data/csvw-metadata.json", encoding="utf-8") as f:
        metadata = json.load(f)

    lines = [
        f"# {metadata['dc:title']}",
        "",
        metadata["dc:description"],
        "",
        "Column definitions come from [csvw-metadata.json](csvw-metadata.json). "
        "Empty cells represent missing values.",
        "",
    ]
    for table in metadata["tables"]:
        filename = table["url"]
        if os.path.basename(filename).startswith("_"):
            continue
        schema = table["tableSchema"]
        lines.extend([
            f"## {filename}",
            "",
            f"**{table['dc:title']}**. {table['dc:description']}",
            "",
            f"[View {filename}]({filename})",
            "",
            "| Column | Description | Type | Required |",
            "| --- | --- | --- | --- |",
        ])
        for column in schema["columns"]:
            datatype = column.get("datatype", "string")
            if isinstance(datatype, dict):
                datatype = datatype.get("base", "string")
            cells = [
                f"`{column['name']}`", column.get("dc:description", ""),
                datatype, "Yes" if column.get("required", False) else "No",
            ]
            lines.append("| " + " | ".join(_table_cell(cell) for cell in cells) + " |")
        lines.append("")
        primary_key = schema.get("primaryKey")
        if primary_key:
            if isinstance(primary_key, str):
                primary_key = [primary_key]
            lines.extend(["Primary key: " + ", ".join(f"`{column}`" for column in primary_key) + ".", ""])

    with open("data/README.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def generate_test_readme():
    """Render module docstrings without importing or running the tests."""
    lines = [
        "# Data integrity tests",
        "",
        "These tests check the person dataset's dates, names, identifiers, "
        "estate memberships, source references, CSVW schema and table sort order. "
        "Tests with known data problems use thresholds and fail when the number "
        "of problems exceeds the baseline. They report counts and suggest lowering "
        "thresholds when the data improves.",
        "",
        "Run tests from `valtiopaivat-persons/`, for example with "
        "`python -m unittest test.estates`. Set `WRITE_UNITTEST_DIAGNOSTICS=true` "
        "to write JSONL diagnostics under `test/results/`. Files prefixed with "
        "an underscore are internal or temporary.",
        "",
    ]
    for path in sorted(glob("test/*.py")):
        if os.path.basename(path).startswith("_"):
            continue
        with open(path, encoding="utf-8") as f:
            description = ast.get_docstring(ast.parse(f.read()))
        lines.extend([f"## {os.path.basename(path)}", ""])
        if description:
            lines.extend([description, ""])

    with open("test/README.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    generate_data_readme()
    generate_test_readme()
