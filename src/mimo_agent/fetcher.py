import asyncio
import logging
from dataclasses import dataclass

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
        push_auth_secret: str = "",
    ):
        self._context = context
        self._platform_url = platform_url
        self._push_url = push_url
        self._push_auth_secret = push_auth_secret

    async def fetch_data(self) -> FetchResult:
        """Fetch data by navigating to the console page and intercepting API responses."""
        page = await self._context.new_page()
        captured: dict[str, dict] = {}

        async def on_response(response):
            url = response.url
            status = response.status
            if "/api/" in url:
                logger.debug("API response: %s %d", url, status)
            if "/api/v1/tokenPlan/usage" in url and status == 200:
                try:
                    captured["usage"] = await response.json()
                    logger.info("Captured usage data")
                except Exception as e:
                    logger.warning("Failed to parse usage response: %s", e)
            elif "/api/v1/tokenPlan/detail" in url and status == 200:
                try:
                    captured["detail"] = await response.json()
                    logger.info("Captured detail data")
                except Exception as e:
                    logger.warning("Failed to parse detail response: %s", e)

        page.on("response", on_response)

        try:
            await page.goto(
                f"{self._platform_url}/console/plan-manage",
                wait_until="domcontentloaded",
                timeout=30000,
            )

            # Check if we got redirected to login
            if "/login" in page.url or "account.xiaomi.com" in page.url:
                return FetchResult(success=False, error="Session expired — redirected to login")

            # Wait for API responses (max 15s)
            for _ in range(30):
                if "usage" in captured and "detail" in captured:
                    break
                await asyncio.sleep(0.5)

            if "usage" not in captured or "detail" not in captured:
                missing = []
                if "usage" not in captured:
                    missing.append("usage")
                if "detail" not in captured:
                    missing.append("detail")
                return FetchResult(success=False, error=f"Timeout waiting for API responses: {missing}")

            logger.info("Captured API data via response interception")
            return FetchResult(
                success=True,
                usage_data=captured["usage"],
                detail_data=captured["detail"],
            )
        except Exception as e:
            logger.error("Fetch failed: %s", e)
            return FetchResult(success=False, error=str(e))
        finally:
            page.remove_listener("response", on_response)
            await page.close()

    async def push_data(self, usage_data: dict, detail_data: dict) -> bool:
        """Push fetched data to ai-plan-insight via the v2 push endpoint."""
        payload = self._build_payload(usage_data, detail_data)
        headers = {}
        if self._push_auth_secret:
            headers["Authorization"] = f"Bearer {self._push_auth_secret}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self._push_url, json=payload, headers=headers)
                if resp.status_code == 401:
                    logger.warning(
                        "Push unauthorized (401) - check PUSH_AUTH_SECRET matches "
                        "ai-plan-insight v2 push_auth_secret"
                    )
                    return False
                if resp.status_code == 404:
                    logger.warning(
                        "Push instance not found (404) - check PUSH_INSTANCE_ID is "
                        "registered in config.v2.json as type=mimo_token_plan, mode=push"
                    )
                    return False
                if resp.status_code == 503:
                    logger.warning("Push rejected (503) - v2 is not available on the server")
                    return False
                resp.raise_for_status()
                logger.info("Pushed data to %s (status=%d)", self._push_url, resp.status_code)
                return True
        except Exception as e:
            logger.warning("Push failed: %s", e)
            return False

    @staticmethod
    def _build_payload(usage_data: dict, detail_data: dict) -> dict:
        """Build a UsageResponse-compatible payload from raw API data."""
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
