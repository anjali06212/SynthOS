from pathlib import Path

import pytest

from services.sql_store import (
    execute_readonly_sql,
    ingest_tabular_file,
    list_project_tables,
    validate_readonly_sql,
)


def test_validate_readonly_sql_allows_select_and_adds_limit():
    sql = validate_readonly_sql("SELECT region, SUM(revenue) FROM sales GROUP BY region")
    assert sql.endswith("LIMIT 100")


def test_validate_readonly_sql_caps_excessive_limit():
    sql = validate_readonly_sql("SELECT * FROM sales LIMIT 5000", max_rows=50)
    assert "LIMIT 50" in sql


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE sales",
        "DELETE FROM sales WHERE id = 1",
        "INSERT INTO sales VALUES (1, 2)",
        "UPDATE sales SET revenue = 0",
        "SELECT * FROM sales; DROP TABLE sales",
        "SELECT * FROM sales -- comment",
        "PRAGMA table_info(sales)",
    ],
)
def test_validate_readonly_sql_rejects_unsafe_queries(bad_sql: str):
    with pytest.raises(ValueError):
        validate_readonly_sql(bad_sql)


def test_ingest_csv_and_query_readonly(tmp_path: Path):
    db_path = tmp_path / "test_tables.db"
    csv_bytes = b"Region,Revenue\nNorth,1200\nSouth,850\nNorth,300\n"
    meta = ingest_tabular_file(
        project_id="proj-1",
        collection_id="col-1",
        item_id="item-1234",
        filename="sales_q4.csv",
        source_type="csv",
        raw_bytes=csv_bytes,
        db_path=db_path,
    )
    assert meta["row_count"] == 3
    tables = list_project_tables("proj-1", db_path=db_path)
    assert len(tables) == 1
    table_name = tables[0]["table_name"]

    res = execute_readonly_sql(
        f"SELECT region, SUM(revenue) AS total FROM {table_name} GROUP BY region ORDER BY total DESC",
        allowed_tables={table_name},
        db_path=db_path,
    )
    assert res["row_count"] == 2
    assert res["rows"][0] == ["North", 1500]
