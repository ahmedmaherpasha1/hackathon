from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    clickhouse_host: str
    clickhouse_port: int = 8443
    clickhouse_user: str = "default"
    clickhouse_password: str
    clickhouse_database: str = "default"
    anthropic_api_key: str
    environment_id: str
    composio_api_key: str
    hex_agent_id: str = ""
    hex_vault_id: str = ""

    model_config = {"env_file": ".env"}


settings = Settings()
