import argparse
import asyncio
import logging
import signal
import sys

from .browser import BrowserManager
from .config import Config
from .fetcher import MimoFetcher
from .reaper import install as install_reaper
from .session import SessionKeeper


def setup_logging(level: str):
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _is_logged_in(url: str) -> bool:
    """A console URL means the session is alive."""
    return "/console" in url


def _is_login_page(url: str) -> bool:
    """A login/SSO URL means we are not yet authenticated."""
    return "/login" in url or "account.xiaomi.com" in url


async def _wait_for_login(context, page, logger) -> bool:
    """Block until the user completes login via the headed browser (noVNC).

    Returns True if login was detected, False if the cookie never landed in time.
    """
    logger.info("Waiting for manual login via noVNC (http://localhost:6080/vnc.html) ...")

    # 1. Poll until we land on the console page.
    while True:
        await asyncio.sleep(2)
        url = page.url
        if _is_logged_in(url):
            logger.info("Login detected (url=%s)", url)
            break
        logger.info("Still waiting for login (url=%s)", url)

    # 2. Wait for platform cookies to be fully persisted.
    logger.info("Waiting for session cookies to be saved...")
    for i in range(15):
        await asyncio.sleep(2)
        cookies = await context.cookies("https://platform.xiaomimimo.com")
        cookie_names = [c["name"] for c in cookies]
        if any("serviceToken" in n or "api-platform" in n for n in cookie_names):
            logger.info("Session cookies detected: %s", cookie_names)
            return True
        logger.info("  Waiting for cookies... (%d/15) cookies: %s", i + 1, cookie_names)

    logger.warning("Platform cookies not detected after 30s, proceeding anyway")
    return False


async def run_setup(cfg: Config):
    """Force a headed login then exit (escape hatch for re-login)."""
    logger = logging.getLogger("mimo_agent")
    install_reaper()
    print("=== MiMo Agent Setup ===")
    print("A browser window will open. Please log in to your MiMo account manually.")
    print("The agent will detect when login is complete and save your session.\n")

    browser = BrowserManager(profile_dir="./profile", headless=False)
    context = await browser.start()
    page = await context.new_page()

    await page.goto(cfg.mimo_platform_url, wait_until="domcontentloaded")

    if _is_logged_in(page.url):
        print("Already logged in -- nothing to do.")
    else:
        await _wait_for_login(context, page, logger)

    await page.wait_for_timeout(3000)
    await page.close()
    await browser.stop()
    print("\nSetup complete! Session saved to ./profile/")


async def _agent_loop(context, cfg: Config, stop_event: asyncio.Event):
    """Run the fetch + push + session-keepalive loop until stopped."""
    logger = logging.getLogger("mimo_agent")

    fetcher = MimoFetcher(
        context=context,
        platform_url=cfg.mimo_platform_url,
        push_url=cfg.push_url,
        push_auth_secret=cfg.push_auth_secret,
    )
    session_keeper = SessionKeeper(
        context=context,
        platform_url=cfg.mimo_platform_url,
    )

    logger.info("Agent started — fetch every %ds, session refresh every %ds",
                cfg.fetch_interval, cfg.session_refresh_interval)

    async def data_loop():
        while not stop_event.is_set():
            try:
                result = await fetcher.fetch_data()
                if result.success:
                    await fetcher.push_data(result.usage_data, result.detail_data)
                else:
                    logger.warning("Fetch failed: %s — triggering session check", result.error)
                    alive = await session_keeper.check_session()
                    if not alive:
                        logger.info("Attempting session refresh...")
                        refreshed = await session_keeper.refresh_session()
                        if not refreshed:
                            logger.error("Session refresh failed. Manual re-login required (--setup)")
            except Exception as e:
                logger.error("Data loop error: %s", e)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=cfg.fetch_interval)
                break
            except asyncio.TimeoutError:
                pass

    async def session_loop():
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=cfg.session_refresh_interval)
                break
            except asyncio.TimeoutError:
                pass
            try:
                alive = await session_keeper.check_session()
                if not alive:
                    logger.info("Periodic session check: dead — attempting refresh")
                    await session_keeper.refresh_session()
            except Exception as e:
                logger.error("Session loop error: %s", e)

    await asyncio.gather(data_loop(), session_loop())


async def run(cfg: Config):
    """Smart entrypoint: log in if needed (headed), then run the agent (headless).

    The persistent ./profile is shared between the headed and headless browsers,
    so cookies captured during manual login are reused for headless fetching.
    """
    logger = logging.getLogger("mimo_agent")
    install_reaper()

    # --- Phase 1: ensure we have a valid session, using a headed browser so the
    # user can log in via noVNC when needed. ---
    headed = BrowserManager(profile_dir="./profile", headless=False)
    context = await headed.start()
    page = await context.new_page()
    await page.goto(cfg.mimo_platform_url, wait_until="domcontentloaded")

    if _is_logged_in(page.url):
        logger.info("Existing session still valid (url=%s) — skipping login", page.url)
    else:
        logger.info("No valid session found — waiting for manual login")
        await _wait_for_login(context, page, logger)

    await page.close()
    await headed.stop()

    # --- Phase 2: reopen headless on the same profile and run the agent loop. ---
    headless = BrowserManager(profile_dir="./profile", headless=True)
    context = await headless.start()

    stop_event = asyncio.Event()

    def _signal_handler():
        logger.info("Shutdown signal received")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    try:
        await _agent_loop(context, cfg, stop_event)
    finally:
        logger.info("Agent shutting down")
        await headless.stop()


def cli():
    parser = argparse.ArgumentParser(description="MiMo Data Agent")
    parser.add_argument("--setup", action="store_true",
                        help="Force a headed manual login then exit (re-login escape hatch)")
    parser.add_argument("--run", action="store_true",
                        help="Run the agent (default: smart mode — log in if needed, then run)")
    args = parser.parse_args()

    cfg = Config()
    setup_logging(cfg.log_level)

    if args.setup:
        asyncio.run(run_setup(cfg))
    else:
        # Default (no args, or --run) => smart run
        asyncio.run(run(cfg))


if __name__ == "__main__":
    cli()
