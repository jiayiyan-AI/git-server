from fastapi import FastAPI

from config import settings
from routers import git, files
from middleware.auth import AuthMiddleware


app = FastAPI(
    title="Git Server",
    description="基于 Dulwich 的 Git HTTP Server",
    version="1.0.0",
)

# 添加鉴权中间件（预留）
if settings.AUTH_ENABLED:
    app.add_middleware(AuthMiddleware)

# 注册路由
app.include_router(git.router)
app.include_router(files.router)


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "ok"}


def run():
    """Entry point for uv run"""
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
    )


if __name__ == "__main__":
    run()
