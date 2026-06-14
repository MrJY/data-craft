"""把打包好的前端挂到 FastAPI 上（仅在镜像内存在 app/static 时生效）。

本地开发没有 app/static/ 目录时 mount_spa 直接返回 False，后端行为完全不变，
前端仍走 Vite dev server + 代理。镜像构建时前端产物被拷到 app/static/，此处接管
静态资源与 SPA history 路由的兜底。
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = (Path(__file__).parent / "static").resolve()


def mount_spa(app: FastAPI) -> bool:
    """存在打包前端则挂载，返回是否挂载。必须在所有 API 路由注册之后调用。"""
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        return False

    # Vite 构建产物的 hashed assets 独立挂载，浏览器可直接请求 /assets/*。
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        # 已存在的静态文件（favicon.svg、icons.svg 等）直接返回，其余路径交给 SPA。
        # API 路由、/docs、/health 已先于本兜底注册，会优先匹配。
        candidate = (STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and STATIC_DIR in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index_file)

    return True
