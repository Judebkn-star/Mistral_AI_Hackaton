"""Settings read from the repo-root .env file. Each external service has a dev fallback,
so the whole demo runs without any key. The UI always shows which mode is live."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Mistral (no key -> rule-based agents, labelled "règles")
    mistral_api_key: str | None = None
    mistral_model_large: str = "mistral-large-4"
    mistral_model_small: str = "mistral-small-latest"
    # USD per million tokens (standard tier). Large 4: $1.36 in / $4.18 out per several sources on
    # 5 Dec 2026; Small: estimate. Confirm on https://mistral.ai/pricing/api/ and override in .env.
    price_large_in: float | None = 1.36
    price_large_out: float | None = 4.18
    price_small_in: float | None = 0.10
    price_small_out: float | None = 0.30

    # ClickHouse (no host -> embedded chDB in .data/chdb, same SQL dialect)
    clickhouse_host: str | None = None
    clickhouse_port: int = 443           # HTTPS; 8443 also works outside restrictive proxies
    clickhouse_user: str = "default"
    clickhouse_password: str = ""
    clickhouse_agent_user: str | None = None      # read-only user for the agents
    clickhouse_agent_password: str = ""
    clickhouse_database: str = "sentinelle"
    chdb_path: Path = ROOT / ".data" / "chdb"

    # Timestral (not importable or disabled -> "mock-seasonal", labelled in the UI)
    timestral_model: str = "mistralai/Timestral-209M"
    timestral_enabled: bool = True

    # Langfuse (no keys -> tracing off, agent outputs still stored in ClickHouse)
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str | None = None

    # Engine
    tick_seconds: float = 5.0          # one tick = one 5-minute bucket -> x60 replay
    forecast_every_ticks: int = 6      # new forecast every 30 simulated minutes
    forecast_horizon_steps: int = 12   # 1 hour ahead
    context_steps: int = 576           # 2 days of 5-minute points
    detect_score: float = 0.5
    detect_consecutive: int = 2
    debate_max_rounds: int = 2
    public_url: str | None = None      # cloudflared tunnel URL, used for the QR code

    @property
    def llm_mode(self) -> str:
        return "mistral" if self.mistral_api_key else "rules"

    @property
    def db_mode(self) -> str:
        return "clickhouse" if self.clickhouse_host else "chdb"

    @property
    def tracing_mode(self) -> str:
        return "langfuse" if (self.langfuse_public_key and self.langfuse_secret_key) else "off"


@lru_cache
def get_settings() -> Settings:
    return Settings()
