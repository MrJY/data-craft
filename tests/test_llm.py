from app.services.llm import SYSTEM_PROMPT


def test_system_prompt_requires_chinese_sql_aliases():
    assert "所有返回列都必须使用中文别名" in SYSTEM_PROMPT
    assert 'count(*) AS "数量"' in SYSTEM_PROMPT
    assert "不要把结果列命名为 value" in SYSTEM_PROMPT
