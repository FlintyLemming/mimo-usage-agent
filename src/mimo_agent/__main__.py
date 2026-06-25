import argparse
import asyncio
import logging
import signal
import sys

from .browser import BrowserManager
from .config import Config
from .fetcher import MimoFetcher
from .session import SessionKeeper


def setup_logging(level: str):
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


async def run_setup(cfg: Config):
    """First-time login: headed browser for manual SSO login."""
    print("=== MiMo Agent Setup ===")
    print("A browser window will open. Please log in to your MiMo account manually.")
    print("The agent will detect when login is complete and save your session.\n")

    browser = BrowserManager(profile_dir="./profile", headless=False)
    context = await browser.start()
    page = await context.new_page()

    await page.goto(cfg.mimo_platform_url, wait_until="domcontentloaded")

    print("Waiting for you to complete login...")
    print("(The browser will close automatically once you're logged in)\n")

    # Poll until we land on the console page
    while True:
        await asyncio.sleep(2)
        url = page.url
        if "/console" in url:
            print(f"Login detected! (url={url})")
            print("Session saved to ./profile/")
            break
        if "/login" not in url and "account.xiaomi.com" not in url:
            # Might be some intermediate page, keep waiting
            pass

    await browser.stop()
    print("\nSetup complete! Run with '--run' to start the agent.")


async def run_agent(cfg: Config):
    """Main agent loop: fetch data + keep session alive."""
    logger = logging.getLogger("mimo_agent")

    browser = BrowserManager(profile_dir="./profile", headless=True)
    context = await browser.start()

    fetcher = MimoFetcher(
        context=context,
        platform_url=cfg.mimo_platform_url,
        push_url=cfg.push_target_url,
    )
    session_keeper = SessionKeeper(
        context=context,
        platform_url=cfg.mimo_platform_url,
    )

    logger.info("Agent started — fetch every %ds, session refresh every %ds",
                cfg.fetch_interval, cfg.session_refresh_interval)

    stop_event = asyncio.Event()

    def _signal_handler():
        logger.info("Shutdown signal received")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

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

    logger.info("Agent shutting down")
    await browser.stop()


def cli():
    parser = argparse.ArgumentParser(description="MiMo Data Agent")
    parser.add_argument("--setup", action="store_true", help="First-time login (headed browser)")
    parser.add_argument("--run", action="store_true", help="Run the agent (headless)")
    args = parser.parse_args()

    if not args.setup and not args.run:
        parser.print_help()
        sys.exit(1)

    cfg = Config()
    setup_logging(cfg.log_level)

    if args.setup:
        asyncio.run(run_setup(cfg))
    else:
        asyncio.run(run_agent(cfg))


if __name__ == "__main__":
    cli()
