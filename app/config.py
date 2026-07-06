from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置：所有值从环境变量 / .env 文件读取。

    字段名与 .env 里的键名对应（不区分大小写），
    没有默认值的字段如果 .env 里缺失，应用启动会直接报错——
    这是刻意的：配置缺失应该在启动时暴露，而不是运行到一半才炸。
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # --- 应用元信息 ---
    app_name: str = "kb-qa-system"
    app_version: str = "0.1.0"
    debug: bool = False

    # --- 数据库 ---
    database_url: str  # 例: postgresql+asyncpg://kb:pass@localhost:5432/kbqa

    # --- LLM / Embedding 服务商 ---
    deepseek_api_key: str
    deepseek_base_url: str = "https://api.deepseek.com"
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"

    # --- 向量库 ---
    qdrant_persist_dir: str = "./qdrant_data"

    # --- 安全 ---
    jwt_secret_key: (
        str  # 生成方式: python -c "import secrets; print(secrets.token_hex(32))"
    )
    jwt_expire_minutes: int = 60 * 24


@lru_cache
def get_settings() -> Settings:
    """全局单例：lru_cache 保证 Settings 只实例化一次（只读一次 .env）。"""
    return Settings()
