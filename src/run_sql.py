"""
run_sql.py
----------
Execute sql/collections_analysis.sql against the checked-in CSVs.

DuckDB registers accounts, contacts, customers, payments, and transcripts,
then runs each numbered statement (headers like "-- 1. PORTFOLIO SNAPSHOT").
One CSV per query, plus summary.txt, is written to outputs/sql/.

The library is ANSI / BigQuery SQL. USING joins and CASE WHEN engaged run
unchanged: DuckDB reads the True/False contact flags as booleans.

Run from the project root:
    python src/run_sql.py
"""

import argparse
import re
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SQL_PATH = ROOT / "sql" / "collections_analysis.sql"
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs" / "sql"

TABLES = ("accounts", "contacts", "customers", "payments", "transcripts")

_HEADER = re.compile(r"^--\s+(\d+)\.\s+(\S.*?)\s*$")
_TITLE_SPLIT = re.compile(r"\s+[—–-]\s+")


def short_title(title):
    """Heading before the em dash, for filenames and the summary."""
    return _TITLE_SPLIT.split(title, maxsplit=1)[0].strip()


def query_filename(query):
    slug = re.sub(r"[^a-z0-9]+", "_", short_title(query["title"]).lower()).strip("_")
    if not slug:
        slug = "query"
    return f"{query['number']:02d}_{slug}.csv"


def split_queries(sql_text):
    """Split the library on comment headers like '-- 1. PORTFOLIO SNAPSHOT'."""
    queries = []
    number = None
    title = None
    lines = []

    def flush():
        if number is None:
            return
        statement = "\n".join(lines).strip()
        if not statement:
            raise ValueError(f"query {number} ({title}) has no SQL")
        queries.append({"number": number, "title": title, "sql": statement})

    for line in sql_text.splitlines():
        match = _HEADER.match(line)
        if match:
            flush()
            number = int(match.group(1))
            title = match.group(2).strip()
            lines = []
            continue
        if number is not None:
            lines.append(line)
    flush()
    if not queries:
        raise ValueError("no numbered queries found")
    return queries


def load_queries(path=None):
    path = Path(path) if path is not None else SQL_PATH
    queries = split_queries(path.read_text(encoding="utf-8"))
    numbers = [query["number"] for query in queries]
    expected = list(range(1, len(queries) + 1))
    if numbers != expected:
        raise ValueError(f"query numbers are {numbers}, expected {expected}")
    return queries


def connect(data_dir=None):
    """In-memory DuckDB database with one view per CSV."""
    data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
    con = duckdb.connect()
    try:
        for name in TABLES:
            path = data_dir / f"{name}.csv"
            if not path.is_file():
                raise FileNotFoundError(path)
            literal = path.resolve().as_posix().replace("'", "''")
            con.execute(
                f"CREATE VIEW {name} AS "
                f"SELECT * FROM read_csv_auto('{literal}', header=true)"
            )
    except Exception:
        con.close()
        raise
    return con


def execute_query(con, query):
    try:
        return con.execute(query["sql"]).df()
    except Exception as exc:
        label = short_title(query["title"])
        raise RuntimeError(f"query {query['number']} ({label}) failed: {exc}") from exc


def _display_path(path):
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def write_results(queries, frames, output_dir=None):
    output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "sql/collections_analysis.sql",
        f"{len(queries)} queries -> {_display_path(output_dir)}/",
        "",
    ]
    for query, frame in zip(queries, frames):
        filename = query_filename(query)
        frame.to_csv(output_dir / filename, index=False)
        lines.append(f"{query['number']}. {short_title(query['title'])}")
        lines.append(
            f"   {len(frame)} rows, {frame.shape[1]} columns -> {filename}"
        )
        lines.append("")
    summary = output_dir / "summary.txt"
    summary.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run sql/collections_analysis.sql in DuckDB and write CSVs."
    )
    parser.add_argument("--data-dir", default=str(DATA_DIR))
    parser.add_argument("--sql", default=str(SQL_PATH))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    args = parser.parse_args(argv)

    try:
        queries = load_queries(args.sql)
        con = connect(args.data_dir)
        try:
            frames = [execute_query(con, query) for query in queries]
        finally:
            con.close()
        summary = write_results(queries, frames, args.output_dir)
    except (OSError, ValueError, RuntimeError, duckdb.Error) as exc:
        print(exc, file=sys.stderr)
        return 1

    print(summary.read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
