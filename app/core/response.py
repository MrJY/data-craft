"""成功响应信封工具。

前端 Axios 拦截器会把 {"code": 0, "data": ...} 自动解包为 data，
因此后端所有成功接口都应通过这里返回统一结构。
"""

from typing import Any


def ok(data: Any = None) -> dict:
    """普通成功响应。data 可以是对象、列表、None 或已序列化字典。"""
    return {"code": 0, "message": "ok", "data": data}


def paginate(items: list, total: int, page: int, page_size: int) -> dict:
    """分页成功响应，统一 items/total/page/page_size 字段名。"""
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})
