import logging
from dataclasses import dataclass, field

import httpx
from playwright.async_api import BrowserContext

logger = logging.getLogger(__name__)


@dataclass
class FetchResult:
    success: bool
    usage_data: dict | None = None
    detail_data: dict | None = None
    error: str | None = None


class MimoFetcher:
    def __init__(
        self,
        context: BrowserContext,
        platform_url: str,
        push_url: str,
    ):
        self._context = context
        self._platform_url = platform_url
        self._push_url = push_url

    async def fetch_data(self) -> FetchResult:
        """Fetch usage and detail data from MiMo API using browser session."""
        usage_url = f"{self._platform_url}/api/v1/tokenPlan/usage"
        detail_url = f"{self._platform_url}/api/v1/tokenPlan/detail"

        try:
            usage_resp, detail_resp = await self._context.request.get(
                usage_url
            ), await self._context.request.get(detail_url)

            if usage_resp.status == 401 or detail_resp.status == 401:
                return FetchResult(success=False, error="HTTP 401 — session expired")

            usage_resp.raise_for_status()
            detail_resp.raise_for_status()

            usage_data = await usage_resp.json()
            detail_data = await detail_resp.json()

            return FetchResult(
                success=True,
                usage_data=usage_data,
                detail_data=detail_data,
            )
        except Exception as e:
            logger.error("Fetch failed: %s", e)
            return FetchResult(success=False, error=str(e))

    async def push_data(self, usage_data: dict, detail_data: dict) -> bool:
        """Push fetched data to ai-plan-insight."""
        payload = self._build_payload(usage_data, detail_data)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self._push_url, json=payload)
                resp.raise_for_status()
                logger.info("Pushed data to %s (status=%d)", self._push_url, resp.status_code)
                return True
        except Exception as e:
            logger.warning("Push failed: %s", e)
            return False

    @staticmethod
    def _build_payload(usage_data: dict, detail_data: dict) -> dict:
        """Build a UsageResponse-compatible payload from raw API data.

        MiMo API response structure:
        - GET /tokenPlan/usage -> {"code": 0, "data": {"usage": {"items": [...]}}}
        - GET /tokenPlan/detail -> {"code": 0, "data": {"planName": "...", ...}}
        Each item in items has: {"name": "plan_total_token", "used": ..., "limit": ...}
        """
        usage_root = (usage_data.get("data") or {}).get("usage") or {}
        detail_root = detail_data.get("data") or {}

        def _find_item(items: list, name: str) -> dict | None:
            for item in items:
                if isinstance(item, dict) and item.get("name") == name:
                    return item
            return None

        def _item_to_limit(label: str, item: dict) -> dict:
            used = float(item.get("used", 0))
            limit = float(item.get("limit", 0))
            pct = (used / limit * 100) if limit > 0 else 0.0
            return {
                "duration": 1,
                "time_unit": f"{label} · {used / 1_000_000:.2f}M / {limit / 1_000_000:.2f}M",
                "limit": "100",
                "used": f"{pct:.2f}",
                "remaining": f"{100 - pct:.2f}",
                "limit_type": "PERCENT",
            }

        items = usage_root.get("items") or []
        limits = []

        plan_item = _find_item(items, "plan_total_token")
        if plan_item:
            limits.append(_item_to_limit("套餐周期", plan_item))

        comp_item = _find_item(items, "compensation_total_token")
        if comp_item and float(comp_item.get("used", 0)) > 0:
            limits.append(_item_to_limit("补偿额度", comp_item))

        balances = {}
        if detail_root.get("currentPeriodEnd"):
            balances["有效期至"] = str(detail_root["currentPeriodEnd"])
        if detail_root.get("expired"):
            balances["状态"] = "已过期"

        return {
            "provider": "小米 MiMo Token Plan",
            "membership_level": detail_root.get("planName") or detail_root.get("planCode"),
            "limits": limits,
            "balances": balances,
        }
