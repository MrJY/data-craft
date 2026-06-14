"""领域服务层包。

services 放跨 API/worker 复用的核心业务逻辑：配置式 SQL 构造、AI SQL 安全校验、
LLM 决策调用等。这里不直接处理 HTTP 响应，也不负责 ORM CRUD。
"""
