import pytest
from unittest.mock import AsyncMock, MagicMock
from mimo_agent.session import SessionKeeper


@pytest.fixture
def mock_context():
    ctx = AsyncMock()
    return ctx


@pytest.fixture
def keeper(mock_context):
    return SessionKeeper(
        context=mock_context,
        platform_url="https://platform.xiaomimimo.com",
    )


def test_keeper_init(keeper):
    """SessionKeeper should initialize with correct state."""
    assert keeper._login_detected is False


@pytest.mark.asyncio
async def test_check_session_alive(keeper, mock_context):
    """Should return True when URL stays on console page."""
    mock_page = AsyncMock()
    mock_page.url = "https://platform.xiaomimimo.com/console/plan-manage"
    mock_page.close = AsyncMock()
    mock_context.new_page.return_value = mock_page

    alive = await keeper.check_session()
    assert alive is True
    mock_page.close.assert_called_once()


@pytest.mark.asyncio
async def test_check_session_dead(keeper, mock_context):
    """Should return False when redirected to login."""
    mock_page = AsyncMock()
    mock_page.url = "https://account.xiaomi.com/pass/login?..."
    mock_page.close = AsyncMock()
    mock_context.new_page.return_value = mock_page

    alive = await keeper.check_session()
    assert alive is False
