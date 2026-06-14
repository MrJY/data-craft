"""LLM 决策服务。

负责把前端聊天消息、系统规则和字段注册表发送给 OpenAI 兼容模型，
并把模型输出解析成 ask/reject/submit 三种动作。真正的 SQL 安全校验
仍由 ai_query.normalize_ai_sql 兜底。
"""

import json
from typing import Any

import httpx

from app.core.config import settings
from app.core.errors import ERR_INVALID_PARAM, AppException
from app.registry import DATASETS, Field


SYSTEM_PROMPT = """你是 DataCraft 的数据分析助手。你的任务是理解用户的数据需求，并基于现有数据结构判断是否能完成。

可用数据只有 PostgreSQL 表 assets：
- asset_id: 素材 ID
- title: 素材标题
- uploader: 上传人
- uploaded_at: 上传时间
- file_size_bytes: 文件大小
- status: 审核状态，取值 approved/rejected/pending
- tags: 标签数组
- city: 城市
- platform: 投放平台
- duration_seconds: 视频时长

你必须遵守：
1. 如果需求涉及不存在的字段或指标，比如点赞数、播放量、评论数、作者账号画像、销售额等，action=reject，并说明当前数据结构不支持。
2. 如果需求缺少必要条件或字段含义不确定，action=ask，向用户追问。比如“某人”没有具体姓名，或“时间范围”不明确但需求依赖时间范围。
3. 如果需求可以直接完成，action=submit，生成一条只读 PostgreSQL SELECT/WITH SQL。SQL 只能查询 assets，不允许写入、删除、修改、建表或多语句。
4. SQL 结果列应包含用户关心的维度和聚合值，且所有返回列都必须使用中文别名；中文别名要用双引号包裹，例如 status AS "审核状态"、count(*) AS "数量"、avg(duration_seconds) AS "平均视频时长"。不要把结果列命名为 value、count、status、avg_duration_seconds 等英文名。
5. action=submit 时额外返回 summary，用一句短中文概括这个任务具体查询什么，适合展示在任务列表。
6. 你只负责生成 SQL 和简短说明，不要执行 SQL，不要校验执行结果。
7. 只返回 JSON，不要 Markdown，不要代码块。

返回格式必须是：
{
  "action": "ask" | "reject" | "submit",
  "message": "给用户看的中文回复",
  "summary": "仅 action=submit 时提供，任务列表展示用的一句话",
  "sql": "仅 action=submit 时提供"
}
"""


def _field_to_dict(field: Field) -> dict[str, Any]:
    """把 registry.Field 转成可放进 prompt 的普通 JSON 对象。"""
    return {
        "type": field.type.value,
        "dimension": field.dimension,
        "measure": field.measure,
        "filter": field.filter,
        "ops": [op.value for op in field.ops],
    }


def dataset_context() -> dict[str, Any]:
    """导出当前字段注册表上下文，让模型知道哪些字段可查、可筛选、可聚合。"""
    out: dict[str, Any] = {}
    for dataset_name, dataset in DATASETS.items():
        out[dataset_name] = {
            "table": dataset["table"],
            "fields": {
                name: _field_to_dict(field)
                for name, field in dataset["fields"].items()
            },
        }
    return out


def _extract_json(content: str) -> dict[str, Any]:
    """从模型回复中提取 JSON，并校验 action 是否在协议范围内。"""
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end >= start:
        text = text[start:end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AppException(ERR_INVALID_PARAM, "大模型返回格式无法解析，请重试") from exc
    if data.get("action") not in {"ask", "reject", "submit"}:
        raise AppException(ERR_INVALID_PARAM, "大模型返回了未知动作，请重试")
    return data


def ask_llm_for_query_decision(*, messages: list[dict[str, str]]) -> dict[str, Any]:
    """调用 LLM 判断用户需求：追问、拒绝，或提交只读 SQL。"""
    key = settings.llm_api_key
    if not key:
        raise AppException(ERR_INVALID_PARAM, "请先配置大模型 API Key")

    endpoint = settings.llm_base_url.rstrip("/") + "/chat/completions"
    model_name = settings.llm_model
    payload = {
        "model": model_name,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            # 字段注册表随代码实时生成，避免 prompt 和 registry 漂移。
            {"role": "system", "content": "字段注册表 JSON：" + json.dumps(dataset_context(), ensure_ascii=False)},
            *messages,
        ],
    }
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                endpoint,
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise AppException(ERR_INVALID_PARAM, f"大模型调用失败: {exc}") from exc

    body = resp.json()
    content = body["choices"][0]["message"]["content"]
    return _extract_json(content)
