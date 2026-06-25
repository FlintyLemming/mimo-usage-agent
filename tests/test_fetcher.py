import pytest
from unittest.mock import AsyncMock, MagicMock
from mimo_agent.fetcher import MimoFetcher, FetchResult


@pytest.fixture
def mock_context():
    ctx = AsyncMock()
    return ctx


@pytest.fixture
def fetcher(mock_context):
    return MimoFetcher(
        context=mock_context,
        platform_url="https://platform.xiaomimimo.com",
        push_url="http://localhost:8000/api/push/mimo",
    )


def test_fetch_result_success():
    result = FetchResult(
        usage_data={"data": {"usage": {}}},
        detail_data={"data": {}},
        success=True,
    )
    assert result.success is True
    assert result.error is None


def test_fetch_result_failure():
    result = FetchResult(success=False, error="HTTP 401")
    assert result.success is False
    assert result.error == "HTTP 401"


def test_build_payload():
    usage_data = {
        "code": 0,
        "data": {
            "usage": {
                "items": [
                    {"name": "plan_total_token", "used": 5000000, "limit": 100000000},
                    {"name": "compensation_total_token", "used": 1000000, "limit": 5000000},
                ]
            }
        },
    }
    detail_data = {
        "code": 0,
        "data": {
            "planName": "Pro Plan",
            "currentPeriodEnd": "2026-07-01T00:00:00Z",
        },
    }
    payload = MimoFetcher._build_payload(usage_data, detail_data)
    assert payload["provider"] == "小米 MiMo Token Plan"
    assert payload["membership_level"] == "Pro Plan"
    assert len(payload["limits"]) == 2
    assert "5.00M" in payload["limits"][0]["time_unit"]
    assert payload["balances"]["有效期至"] == "2026-07-01T00:00:00Z"


@pytest.mark.asyncio
async def test_fetch_data_intercepts_responses(fetcher, mock_context):
    """fetch_data should navigate to console and intercept API responses."""
    import asyncio

    mock_page = AsyncMock()
    mock_page.url = "https://platform.xiaomimimo.com/console/plan-manage"

    # Simulate response events being captured
    captured_handlers = {}

    def on_response(event, handler):
        captured_handlers[event] = handler

    def remove_listener(event, handler):
        pass

    mock_page.on = on_response
    mock_page.remove_listener = remove_listener
    mock_page.close = AsyncMock()

    # Make goto trigger the response handlers with mock data
    async def fake_goto(*args, **kwargs):
        handler = captured_handlers.get("response")
        if handler:
            usage_resp = AsyncMock()
            usage_resp.url = "https://platform.xiaomimimo.com/api/v1/tokenPlan/usage"
            usage_resp.status = 200
            usage_resp.json = AsyncMock(return_value={"code": 0, "data": {"usage": {"items": []}}})

            detail_resp = AsyncMock()
            detail_resp.url = "https://platform.xiaomimimo.com/api/v1/tokenPlan/detail"
            detail_resp.status = 200
            detail_resp.json = AsyncMock(return_value={"code": 0, "data": {"planName": "Test"}})

            await handler(usage_resp)
            await handler(detail_resp)

    mock_page.goto = fake_goto
    mock_context.new_page = AsyncMock(return_value=mock_page)

    result = await fetcher.fetch_data()
    assert result.success is True
    assert result.usage_data is not None
    assert result.detail_data is not None


@pytest.mark.asyncio
async def test_fetch_data_detects_login_redirect(fetcher, mock_context):
    """fetch_data should detect redirect to login page."""
    mock_page = AsyncMock()
    mock_page.url = "https://account.xiaomi.com/pass/login?..."
    mock_page.on = MagicMock()
    mock_page.remove_listener = MagicMock()
    mock_page.close = AsyncMock()
    mock_context.new_page = AsyncMock(return_value=mock_page)

    result = await fetcher.fetch_data()
    assert result.success is False
    assert "login" in result.error.lower() or "expired" in result.error.lower()
