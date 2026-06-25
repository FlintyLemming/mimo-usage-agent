"""Reap Chromium zombies that get re-parented to the Python process.

When Playwright's headed browser is closed, its child processes
(crashpad/zygote/gpu) are re-parented to PID 1. Inside our container PID 1 is
this Python process (entrypoint.sh uses `exec python ...`). Python does not
reap these by default, so they linger as <defunct> zombies.

Call :func:`install` once at startup (before launching browsers) to become a
child subreaper and arrange for dead children to be reaped. On Linux under
asyncio we use the running event loop to handle SIGCHLD; otherwise we fall back
to a plain signal handler.
"""
import logging
import os
import signal

logger = logging.getLogger(__name__)


def _reap(*_):
    """Reap all currently-dead children (non-blocking)."""
    reaped = 0
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)  # os.WAIT_ANY == -1
            if pid == 0:
                break
            reaped += 1
        except ChildProcessError:
            break
        except OSError:
            break
    if reaped:
        logger.debug("Reaped %d zombie child(ren)", reaped)


def _become_subreaper():
    """Mark this process as a child subreaper on Linux (no-op elsewhere)."""
    try:
        import ctypes
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        PR_SET_CHILD_SUBREAPER = 36
        rc = libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
        if rc != 0:
            logger.warning("prctl(PR_SET_CHILD_SUBREAPER) failed (rc=%d)", rc)
        else:
            logger.debug("Installed as child subreaper")
    except Exception as e:
        # Non-Linux (e.g. dev/test on macOS) — no-op
        logger.debug("subreaper not available on this platform: %s", e)


def install():
    """Become a subreaper and reap children on SIGCHLD.

    Call once at startup. If an asyncio event loop is running, SIGCHLD is
    handled via the loop (preferred); otherwise a plain signal handler is used.
    """
    _become_subreaper()

    try:
        import asyncio
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None:
        loop.add_signal_handler(signal.SIGCHLD, _reap)
    else:
        # No running loop yet (e.g. called from sync code before asyncio.run)
        signal.signal(signal.SIGCHLD, _reap)
