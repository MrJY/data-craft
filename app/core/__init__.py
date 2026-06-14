"""基础设施包。

这里放跨业务模块复用的底层能力：配置、数据库会话、统一响应、异常处理和 SPA 挂载。
业务规则不要放在 core，避免反向依赖 api/repositories/services。
"""
