"""AI SQL 安全执行服务。

AI 生成的 SQL 不走配置式 query_builder，因此这里提供第二道安全闸：
只允许单条 SELECT/WITH 查询，剥离字符串和注释后拦截写操作与高危函数，
执行时再设置 statement_timeout 控制单条查询耗时。
"""

from datetime import datetime
from decimal import Decimal
import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.errors import ERR_INVALID_CONFIG, AppException


VALUE_ALIAS = "value"
# 写操作关键字 + 高危函数（文件/大对象/跨库读取）。校验前会先剥离字符串与注释，
# 所以这里命中的一定是真正的标识符，而非字符串字面量里的同名词。
FORBIDDEN_SQL_TOKENS = (
    "insert", "update", "delete", "drop", "alter", "truncate", "create",
    "grant", "revoke", "copy", "call", "execute", "merge", "vacuum",
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "lo_import", "lo_export", "dblink", "pg_sleep",
)
STATEMENT_TIMEOUT_MS = 30_000


def _jsonable(v: Any) -> Any:
    """把数据库结果转换成 JSON 可序列化值。"""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def _strip_strings_and_comments(sql: str) -> str:
    """把 '字符串字面量'、-- 行注释、/* 块注释 替换成空格，只保留 SQL 结构与标识符。

    单次扫描同时处理三者，避免「先去注释把字符串里的 -- 当成注释」这类顺序错误。
    """
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if ch == "'":  # 单引号字符串，'' 为转义
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
        elif ch == "-" and nxt == "-":  # 行注释到行尾
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":  # 块注释
            i += 2
            while i < n and not (sql[i] == "*" and i + 1 < n and sql[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def normalize_ai_sql(sql: str) -> str:
    """规范化并校验 AI SQL，返回去掉尾部分号后的安全查询。"""
    normalized = sql.strip().rstrip(";").strip()
    if not normalized:
        raise AppException(ERR_INVALID_CONFIG, "SQL 不能为空")
    # 安全校验只看剥离字符串/注释后的结构，避免把字面量里的词（如 title ILIKE '%delete%'）误判为语句。
    safe = _strip_strings_and_comments(normalized).strip()
    lowered = safe.lower()
    if ";" in safe:
        raise AppException(ERR_INVALID_CONFIG, "AI SQL 只允许提交单条查询语句")
    if not (lowered.startswith("select ") or lowered.startswith("with ")):
        raise AppException(ERR_INVALID_CONFIG, "AI SQL 只允许 SELECT 查询")
    tokens = set(re.findall(r"[a-z_][a-z0-9_]*", lowered))
    # 用 token 级匹配，避免把字段名的一部分误判为高危关键字。
    for token in FORBIDDEN_SQL_TOKENS:
        if token in tokens:
            raise AppException(ERR_INVALID_CONFIG, f"AI SQL 不允许包含 {token}")
    return normalized


def execute_ai_sql(conn: Connection, sql: str) -> dict:
    """执行通过安全校验的 AI SQL，并返回统一查询结果结构。"""
    query_sql = normalize_ai_sql(sql)
    # 限制单条 AI 查询的执行时长，避免恶意/低效 SQL 拖垮 worker。SET LOCAL 随本事务提交即失效。
    conn.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))
    result = conn.execute(text(query_sql))
    columns = list(result.keys())
    rows = [[_jsonable(c) for c in row] for row in result.fetchall()]
    return {"columns": columns, "rows": rows, "total_rows": len(rows)}
