import logging

from playwright.async_api import BrowserContext

logger = logging.getLogger(__name__)


class SessionKeeper:
    def __init__(self, context: BrowserContext, platform_url: str):
        self._context = context
        self._platform_url = platform_url
        self._login_detected = False

    async def check_session(self) -> bool:
        """Open a tab, navigate to platform, check if session is alive."""
        page = await self._context.new_page()
        try:
            await page.goto(
                f"{self._platform_url}/console/plan-manage",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            current_url = page.url
            is_alive = "/login" not in current_url and "account.xiaomi.com" not in current_url
            if is_alive:
                logger.info("Session alive (url=%s)", current_url)
            else:
                logger.warning("Session dead -- redirected to login (url=%s)", current_url)
            return is_alive
        except Exception as e:
            logger.error("Session check failed: %s", e)
            return False
        finally:
            await page.close()

    async def refresh_session(self) -> bool:
        """Attempt to re-navigate and re-establish session without full login."""
        page = await self._context.new_page()
        try:
            await page.goto(self._platform_url, wait_until="domcontentloaded", timeout=30000)
            # If we land on login page, session is truly dead -- need manual intervention
            if "/login" in page.url or "account.xiaomi.com" in page.url:
                logger.error("Session refresh failed -- login required")
                self._login_detected = True
                return False
            logger.info("Session refreshed successfully")
            return True
        except Exception as e:
            logger.error("Session refresh error: %s", e)
            return False
        finally:
            await page.close()
