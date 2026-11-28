"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import continuation, resource, cross_module

# 固定前缀的 /api/cross 与 /api/continuation 必须排在 /api/{module} 之前。
ROUTERS = [cross_module, continuation, resource]
