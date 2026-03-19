from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="development", alias="APP_ENV")
    backend_host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    frontend_origin: str = Field(default="http://localhost:5173", alias="FRONTEND_ORIGIN")

    jenkins_base_url: str = Field(default="http://localhost:8080", alias="JENKINS_BASE_URL")
    jenkins_username: str | None = Field(default=None, alias="JENKINS_USERNAME")
    jenkins_api_token: str | None = Field(default=None, alias="JENKINS_API_TOKEN")
    jenkins_job_name: str = Field(default="test-pipline", alias="JENKINS_JOB_NAME")
    jenkins_report_path: str = Field(default="cucumber-report.json", alias="JENKINS_REPORT_PATH")
    jenkins_verify_ssl: bool = Field(default=True, alias="JENKINS_VERIFY_SSL")
    mock_jenkins_report_file: str | None = Field(default=None, alias="MOCK_JENKINS_REPORT_FILE")
    pipelines_config_path: str = Field(default="config/pipelines.json", alias="PIPELINES_CONFIG_PATH")

    ai_provider: str = Field(default="ollama", alias="AI_PROVIDER")
    ai_api_key: str | None = Field(default=None, alias="AI_API_KEY")
    ai_model: str = Field(default="phi3", alias="AI_MODEL")
    ai_base_url: str = Field(default="http://localhost:11434", alias="AI_BASE_URL")


@lru_cache
def get_settings() -> Settings:
    return Settings()
