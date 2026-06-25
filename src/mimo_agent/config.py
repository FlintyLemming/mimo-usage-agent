from pydantic_settings import BaseSettings


class Config(BaseSettings):
    mimo_platform_url: str = "https://platform.xiaomimimo.com"
    push_target_url: str = "http://ai-plan-insight:8000/api/push/mimo"
    fetch_interval: int = 30
    session_refresh_interval: int = 10800
    log_level: str = "INFO"

    model_config = {"env_prefix": ""}

    @property
    def token_usage_url(self) -> str:
        return f"{self.mimo_platform_url}/api/v1/tokenPlan/usage"

    @property
    def token_detail_url(self) -> str:
        return f"{self.mimo_platform_url}/api/v1/tokenPlan/detail"
