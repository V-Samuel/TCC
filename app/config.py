from functools import lru_cache
from typing import List, Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações centralizadas da aplicação carregadas via variáveis de ambiente (.env)."""

    project_name: str = "Motor de Interoperabilidade e Borda em Saúde"
    version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True

    # IPFS Kubo
    ipfs_rpc_url: str = "http://127.0.0.1:5001/api/v0"
    ipfs_gateway_url: str = "http://127.0.0.1:8081/ipfs"

    # HAPI FHIR JPA Server
    fhir_base_url: str = "http://localhost:8080/fhir"

    # OCR
    ocr_provider: str = "mock"  # "mock" ou "aws_textract"

    # AWS Textract (quando ocr_provider="aws_textract")
    aws_region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None

    # CORS
    cors_origins: List[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("ipfs_rpc_url", "ipfs_gateway_url", "fhir_base_url")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")


@lru_cache()
def get_settings() -> Settings:
    """Retorna uma instância única de configurações (Singleton cacheado)."""
    return Settings()
