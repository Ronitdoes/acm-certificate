from pydantic_settings import BaseSettings
from typing import Optional, List, Union
import json
import os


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
    
    # CORS — accepts a JSON array string or a Python list
    # e.g.  CORS_ORIGINS=["https://your-app.vercel.app"]
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:5173", "http://localhost:3000"]

    @property
    def cors_origins_list(self) -> List[str]:
        if isinstance(self.CORS_ORIGINS, str):
            try:
                return json.loads(self.CORS_ORIGINS)
            except json.JSONDecodeError:
                # Support comma-separated fallback: https://a.com,https://b.com
                return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return self.CORS_ORIGINS

    # Supabase Storage
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    
    # App
    ENV: str = "development"
    APP_NAME: str = "ACM Certificate System"
    
    # Email — provider selection
    # Set EMAIL_PROVIDER=resend for production (Render blocks SMTP on free tier)
    # Set EMAIL_PROVIDER=smtp for local development
    EMAIL_PROVIDER: str = "resend"

    # Resend (https://resend.com — free: 3 000 emails/month)
    RESEND_API_KEY: str = ""
    # The "From" address must be a verified domain in your Resend account.
    # While testing, you can use: onboarding@resend.dev  (sends only to your own address)
    EMAIL_FROM: str = "onboarding@resend.dev"

    # SMTP (local dev fallback — not usable on Render free tier)
    EMAIL_HOST: str = ""
    EMAIL_PORT: int = 587
    EMAIL_USERNAME: str = ""
    EMAIL_PASSWORD: str = ""
    EMAIL_USE_TLS: bool = True
    
    # Frontend URL for verification links in emails
    FRONTEND_VERIFY_URL: str = "http://localhost:5173/verify"
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
