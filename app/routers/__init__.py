"""路由共用：服务标识与收敛异常的安全路由。"""
from __future__ import annotations

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

SERVICE_NAME = "gaoshu-ai-study"
API_VERSION = 1


class SafeRoute(APIRoute):
    """隐藏 422 原始入参（尤其是登录口令），并把未预期异常收敛为固定中文错误体。"""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                return await original(request)
            except RequestValidationError:
                raise HTTPException(
                    status_code=422, detail={"code": "invalid_request", "message": "请求参数无效"}
                ) from None
            except HTTPException:
                raise
            except StarletteHTTPException as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail={"code": "invalid_request", "message": "请求无效"},
                    headers=getattr(exc, "headers", None),
                ) from None
            except Exception:
                raise HTTPException(
                    status_code=500,
                    detail={"code": "internal_error", "message": "服务暂时不可用，请稍后再试"},
                ) from None

        return handler
