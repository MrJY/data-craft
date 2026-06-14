import pytest

from app.core.errors import AppException
from app.services.ai_query import normalize_ai_sql


def test_allows_select_with_forbidden_word_in_string_literal():
    # 'delete'/'update' 出现在字符串字面量里不应被误判为写操作
    sql = "SELECT title FROM assets WHERE title ILIKE '%delete this update%'"
    assert normalize_ai_sql(sql) == sql


def test_allows_with_cte():
    sql = "WITH t AS (SELECT status FROM assets) SELECT status FROM t"
    assert normalize_ai_sql(sql) == sql


def test_strips_trailing_semicolon():
    assert normalize_ai_sql("SELECT 1 FROM assets;") == "SELECT 1 FROM assets"


@pytest.mark.parametrize("sql", [
    "DELETE FROM assets",
    "UPDATE assets SET status = 'x'",
    "SELECT 1 FROM assets; DROP TABLE assets",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT lo_import('/etc/passwd')",
    "SELECT * FROM assets -- harmless\n; DELETE FROM assets",
])
def test_rejects_unsafe_sql(sql):
    with pytest.raises(AppException):
        normalize_ai_sql(sql)
