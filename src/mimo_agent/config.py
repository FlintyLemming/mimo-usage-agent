from pydantic_settings import BaseSettings


class Config(BaseSettings):
    mimo_platform_url: str = "https://platform.xiaomimimo.com"
    # Base URL of the ai-plan-insight server (scheme + host [+ port]). The v2
    # push path is appended in `push_url`; do not include `/api/push/...` here.
    push_target_url: str = "http://ai-plan-insight:8000"
    # v2 instance id. Must match a push instance registered in ai-plan-insight's
    # config.v2.json with type="mimo_token_plan" and mode="push".
    push_instance_id: str = "mimo"
    # Bearer token for the v2 push endpoint. Must equal the `push_auth_secret`
    # configured on the ai-plan-insight server (required when enforce_push_auth=true).
    push_auth_secret: str = ""
    fetch_interval: int = 30
    session_refresh_interval: int = 10800
    log_level: str = "INFO"

    model_config = {"env_prefix": ""}

    @property
    def push_url(self) -> str:
        """v2 push endpoint: {base}/api/push/v2/{instance_id}."""
        base = self.push_target_url.rstrip("/")
        return f"{base}/api/push/v2/{self.push_instance_id}"

    @property
    def token_usage_url(self) -> str:
        return f"{self.mimo_platform_url}/api/v1/tokenPlan/usage"

    @property
    def token_detail_url(self) -> str:
        return f"{self.mimo_platform_url}/api/v1/tokenPlan/detail"
