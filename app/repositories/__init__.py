"""数据访问层包。

Repository 负责围绕 ORM model 做持久化、分页查询和轻量业务约束；
复杂查询生成与执行逻辑放在 services，HTTP 入参处理放在 api。
"""
