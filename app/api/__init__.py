"""HTTP API 路由包。

各模块只负责 HTTP 入参解析、调用 repository/service、并用统一响应信封返回结果；
业务校验和 SQL 生成逻辑下沉到 app.repositories 与 app.services。
"""
