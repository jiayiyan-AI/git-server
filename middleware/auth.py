from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware


class AuthMiddleware(BaseHTTPMiddleware):
    """
    预留鉴权接口，当前实现为透传。
    后续可扩展支持：
    - Basic Auth
    - Token Auth
    - OAuth2
    - 基于 thread_id 的权限控制
    """

    async def dispatch(self, request: Request, call_next):
        # TODO: 实现鉴权逻辑
        # thread_id = self._extract_thread_id(request.url.path)
        # user = await self.authenticate(request)
        # await self.authorize(user, thread_id, action)
        return await call_next(request)

    def _extract_thread_id(self, path: str) -> str:
        """从路径中提取 thread_id"""
        parts = path.strip("/").split("/")
        if parts:
            return parts[0]
        return ""
