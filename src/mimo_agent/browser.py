import logging
from pathlib import Path

from playwright.async_api import async_playwright, BrowserContext, Playwright

logger = logging.getLogger(__name__)

ANTI_DETECT_ARGS = [
    "--disable-blink-features=AutomationControlled",
]

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class BrowserManager:
    def __init__(self, profile_dir: str = "./profile", headless: bool = True):
        self._profile_dir = Path(profile_dir)
        self._headless = headless
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise RuntimeError("Browser not started. Call start() first.")
        return self._context

    async def start(self) -> BrowserContext:
        self._profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self._profile_dir),
            headless=self._headless,
            args=ANTI_DETECT_ARGS,
            user_agent=DEFAULT_USER_AGENT,
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        logger.info("Browser started (headless=%s, profile=%s)", self._headless, self._profile_dir)
        return self._context

    async def stop(self):
        if self._context:
            await self._context.close()
            self._context = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None
        logger.info("Browser stopped")
