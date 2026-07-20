from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置：所有值从环境变量 / .env 文件读取。

    字段名与 .env 里的键名对应（不区分大小写），
    没有默认值的字段如果 .env 里缺失，应用启动会直接报错——
    这是刻意的：配置缺失应该在启动时暴露，而不是运行到一半才炸。
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- 应用元信息 ---
    app_name: str = "kb-qa-system"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    # --- 数据库 ---
    database_url: str  # 例: postgresql+asyncpg://kb:pass@localhost:5432/kbqa
    redis_url: str = "redis://localhost:6379/0"

    # --- LLM / Embedding 服务商 ---
    deepseek_api_key: str
    deepseek_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-v4-flash"
    llm_timeout_seconds: float = 90.0
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_model: str = "BAAI/bge-m3"
    embedding_timeout_seconds: float = 30.0

    # --- 向量库 ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "kb_chunks"

    # --- 安全 ---
    jwt_secret_key: (
        str  # 生成方式: python -c "import secrets; print(secrets.token_hex(32))"
    )
    jwt_expire_minutes: int = 60 * 24
    auth_cookie_name: str = "kbqa_session"
    csrf_cookie_name: str = "kbqa_csrf"
    cookie_secure: bool = False
    cookie_domain: str | None = None

    # --- 文件与检索 ---
    upload_dir: Path = Path("./uploads")
    markdown_docx_max_bytes: int = 50 * 1024 * 1024
    pdf_max_bytes: int = 100 * 1024 * 1024
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.45
    chunk_max_chars: int = 800
    chunk_overlap_chars: int = 100

    # --- 运行保护与成本 ---
    login_attempts_per_minute: int = 10
    monthly_budget_cny: float = 500.0
    budget_alert_ratio: float = 0.8
    llm_input_cny_per_million_tokens: float = 1.0
    llm_output_cny_per_million_tokens: float = 2.0
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.environment == "production":
            missing = []
            normalized_secret = self.jwt_secret_key.lower()
            if len(self.jwt_secret_key) < 32 or any(
                marker in normalized_secret
                for marker in ("replace", "change-me", "example", "secret-key")
            ):
                missing.append("JWT_SECRET_KEY(至少32字符)")
            if not self.deepseek_api_key:
                missing.append("DEEPSEEK_API_KEY")
            if not self.siliconflow_api_key:
                missing.append("SILICONFLOW_API_KEY")
            if not self.cookie_secure:
                missing.append("COOKIE_SECURE=true")
            if missing:
                raise ValueError("生产配置缺失或不安全: " + ", ".join(missing))
        if not 0 < self.retrieval_min_score <= 1:
            raise ValueError("RETRIEVAL_MIN_SCORE 必须在 (0, 1] 内")
        if self.chunk_overlap_chars >= self.chunk_max_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS 必须小于 CHUNK_MAX_CHARS")
        if self.monthly_budget_cny <= 0:
            raise ValueError("MONTHLY_BUDGET_CNY 必须大于 0")
        if not 0 < self.budget_alert_ratio <= 1:
            raise ValueError("BUDGET_ALERT_RATIO 必须在 (0, 1] 内")
        if (
            min(
                self.llm_input_cny_per_million_tokens,
                self.llm_output_cny_per_million_tokens,
            )
            < 0
        ):
            raise ValueError("LLM token 单价不能为负数")
        return self


@lru_cache
def get_settings() -> Settings:
    """全局单例：lru_cache 保证 Settings 只实例化一次（只读一次 .env）。"""
    return Settings()
