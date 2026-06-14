"""统一异常与错误响应。

业务层抛 AppException，FastAPI 全局异常处理器负责转换成统一响应信封：
{"code": 非 0 错误码, "message": 错误文案, "data": None}。
"""

from fastapi import Request
from fastapi.responses import JSONResponse

# 错误码分段：400xx 参数/配置非法，404xx 不存在，409xx 冲突，422xx 语义校验失败，500xx 内部
ERR_INVALID_PARAM = 40001       # 参数非法
ERR_INVALID_CONFIG = 42201      # 指标配置语义非法（字段不在白名单/操作符不允许等）
ERR_NOT_FOUND = 40401           # 资源不存在
ERR_METRIC_DISABLED = 42202     # 指标已停用
ERR_NAME_CONFLICT = 40901       # 指标名重复
ERR_METRIC_IN_USE = 40902       # 指标被任务引用，禁止删除
ERR_INTERNAL = 50001            # 内部错误

_HTTP_BY_PREFIX = {"400": 400, "404": 404, "409": 409, "422": 422, "500": 500}


class AppException(Exception):
    """业务可预期异常。

    code 用于前后端稳定识别错误类型；http_status 可显式覆盖，
    默认按错误码前三位映射 HTTP 状态码。
    """

    def __init__(self, code: int, message: str, http_status: int | None = None):
        self.code = code
        self.message = message
        self.http_status = http_status or _HTTP_BY_PREFIX.get(str(code)[:3], 400)
        super().__init__(message)


def _body(code: int, message: str) -> dict:
    """构造失败响应信封，保持和成功响应 ok() 的结构一致。"""
    return {"code": code, "message": message, "data": None}


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """处理业务异常，保留业务错误码和可读错误信息。"""
    return JSONResponse(status_code=exc.http_status, content=_body(exc.code, exc.message))


async def validation_exception_handler(request: Request, exc) -> JSONResponse:
    # 把 FastAPI/Pydantic 的请求体校验错误统一成 {code, message, data} 信封
    errors = exc.errors()
    if errors:
        first = errors[0]
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        msg = f"{loc}: {first.get('msg')}" if loc else first.get("msg", "参数校验失败")
    else:
        msg = "参数校验失败"
    return JSONResponse(status_code=422, content=_body(ERR_INVALID_PARAM, msg))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底未预期异常：避免把内部堆栈和实现细节暴露给前端。"""
    return JSONResponse(status_code=500, content=_body(ERR_INTERNAL, "内部错误"))
