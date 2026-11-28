"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。
"""
from __future__ import annotations

from typing import Any

from app.seed import DOMAIN_SEED, SEED_ROWS


class Store:
    def __init__(self) -> None:
        self._tables: dict[str, list[dict[str, Any]]] = self._seed_tables()
        self._domain_tables: dict[str, list[dict[str, Any]]] = self._seed_domain_tables()

    @staticmethod
    def _seed_tables() -> dict[str, list[dict[str, Any]]]:
        return {
            name: [dict(row) for row in rows] for name, rows in SEED_ROWS.items()
        }

    @staticmethod
    def _seed_domain_tables() -> dict[str, list[dict[str, Any]]]:
        """续学凭据、报名、成绩更正等过程数据不占用 18 个业务模块的题位。"""
        return {
            name: [dict(row) for row in rows] for name, rows in DOMAIN_SEED.items()
        }

    def reset(self) -> None:
        """恢复示例数据。测试和演示脚本用它隔离每次业务流转。"""
        self._tables = self._seed_tables()
        self._domain_tables = self._seed_domain_tables()

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def domain_rows(self, name: str) -> list[dict[str, Any]]:
        """过程数据表：续学凭据、报名受理、工序考核与成绩更正。"""
        return self._domain_tables.setdefault(name, [])

    def domain_find(self, name: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.domain_rows(name):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def overview(self) -> dict[str, object]:
        modules: list[dict[str, object]] = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append({
                "name": name,
                "created": len(rows),
                "pending": sum(1 for row in rows if row.get("pending")),
                "abnormal": sum(1 for row in rows if row.get("abnormal")),
            })
        cards = [
            {"label": "业务模块", "value": len(modules)},
            {"label": "今日新增", "value": sum(int(item["created"]) for item in modules)},
            {"label": "待处理", "value": sum(int(item["pending"]) for item in modules)},
            {"label": "异常量", "value": sum(int(item["abnormal"]) for item in modules)},
        ]
        return {"cards": cards, "modules": modules}


store = Store()
