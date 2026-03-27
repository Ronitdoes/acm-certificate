from typing import List, Union
import json

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/acm_certificates"

    # JWT
    SECRET_KEY: str = "your-secret-key-here-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Admin
    ADMIN_EMAIL: str = "admin@acmclub.com"
    ADMIN_PASSWORD: str = "admin123"
    INIT_SETUP_TOKEN: str = ""

    # CORS accepts a JSON array string or a Python list.
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:5173", "http://localhost:3000"]

    @property
    def cors_origins_list(self) -> List[str]:
        if isinstance(self.CORS_ORIGINS, str):
            try:
                return json.loads(self.CORS_ORIGINS)
            except json.JSONDecodeError:
                return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        return self.CORS_ORIGINS

    # Supabase Storage
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""

    # App
    ENV: str = "development"
    APP_NAME: str = "ACM Certificate System"

    # Email provider
    EMAIL_PROVIDER: str = "brevo"

    # Brevo transactional email
    BREVO_API_KEY: str = ""
    BREVO_SENDER_EMAIL: str = ""
    BREVO_SENDER_NAME: str = "ACM Student Chapter, MUJ"

    # Optional legacy providers still supported by older env files
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""
    EMAIL_HOST: str = ""
    EMAIL_PORT: int = 587
    EMAIL_USERNAME: str = ""
    EMAIL_PASSWORD: str = ""
    EMAIL_USE_TLS: bool = True

    # Frontend URL for verification links in emails
    FRONTEND_VERIFY_URL: str = "http://localhost:5173/verify"

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.ENV.lower() != "production":
            return self

        weak_secret = (
            not self.SECRET_KEY
            or self.SECRET_KEY == "your-secret-key-here-change-in-production"
            or len(self.SECRET_KEY) < 32
        )
        if weak_secret:
            raise ValueError(
                "In production, SECRET_KEY must be set and at least 32 characters long."
            )

        if self.ADMIN_PASSWORD == "admin123":
            raise ValueError("In production, ADMIN_PASSWORD must not use default value.")

        origins = self.cors_origins_list
        if not origins or "*" in origins:
            raise ValueError(
                "In production, CORS_ORIGINS must be a non-empty allowlist and cannot contain '*'."
            )

        return self

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
