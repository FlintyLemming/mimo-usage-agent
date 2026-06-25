import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from mimo_agent.fetcher import MimoFetcher, FetchResult


@pytest.fixture
def mock_context():
    """Create a mock Playwright browser context."""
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
    """FetchResult should represent a successful fetch."""
    result = FetchResult(
        usage_data={"data": {"usage": {}}},
        detail_data={"data": {}},
        success=True,
    )
    assert result.success is True
    assert result.error is None


def test_fetch_result_failure():
    """FetchResult should represent a failed fetch."""
    result = FetchResult(success=False, error="HTTP 401")
    assert result.success is False
    assert result.error == "HTTP 401"


def test_build_payload():
    """_build_payload should parse MiMo API response into push payload."""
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
async def test_fetch_data_returns_fetch_result(fetcher, mock_context):
    """fetch_data should return a FetchResult."""
    usage_resp = AsyncMock()
    usage_resp.status = 200
    usage_resp.json = AsyncMock(return_value={
        "code": 0,
        "data": {"usage": {"items": [{"name": "plan_total_token", "used": 0, "limit": 0}]}},
    })

    detail_resp = AsyncMock()
    detail_resp.status = 200
    detail_resp.json = AsyncMock(return_value={"code": 0, "data": {"planName": "Test"}})

    mock_context.request.get = AsyncMock(side_effect=[usage_resp, detail_resp])

    result = await fetcher.fetch_data()
    assert isinstance(result, FetchResult)
    assert result.success is True


@pytest.mark.asyncio
async def test_fetch_data_handles_401(fetcher, mock_context):
    """fetch_data should detect 401 and return failure."""
    resp = AsyncMock()
    resp.status = 401

    mock_context.request.get = AsyncMock(return_value=resp)

    result = await fetcher.fetch_data()
    assert result.success is False
    assert "401" in result.error
