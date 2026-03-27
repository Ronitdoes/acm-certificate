from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from datetime import timedelta

from database import get_db
from schemas import AdminLogin, AdminCreate, TokenResponse, AdminResponse
from auth import create_access_token, authenticate_admin, get_current_admin
from crud import create_admin, get_admin_by_email
from config import settings
from models import Admin
from security import SimpleRateLimiter

router = APIRouter(prefix="/api/auth", tags=["auth"])
login_limiter = SimpleRateLimiter(max_requests=10, window_seconds=60)


def _set_auth_cookie(response: Response, token: str):
    is_secure = settings.ENV.lower() == "production"
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=is_secure,
        samesite="strict",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


def _clear_auth_cookie(response: Response):
    response.delete_cookie(key="access_token", path="/")


@router.post("/register", response_model=AdminResponse)
def register(
    admin_data: AdminCreate,
    db: Session = Depends(get_db),
    x_setup_token: str | None = Header(default=None),
):
    """Register a new admin (only allowed for initial setup)"""
    admin_count = db.query(Admin).count()
    if admin_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin registration is closed",
        )

    if settings.ENV.lower() == "production":
        if not settings.INIT_SETUP_TOKEN or x_setup_token != settings.INIT_SETUP_TOKEN:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Not found",
            )

    existing_admin = get_admin_by_email(db, admin_data.email)
    if existing_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    new_admin = create_admin(db, admin_data.email, admin_data.password)
    return new_admin


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: AdminLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Login admin and get access token"""
    client_key = request.client.host if request.client else "unknown"
    if not login_limiter.allow(client_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
        )

    admin = authenticate_admin(db, credentials.email, credentials.password)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    
    access_token_expires = timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    access_token = create_access_token(
        data={"sub": admin.email}, expires_delta=access_token_expires
    )
    _set_auth_cookie(response, access_token)
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


@router.post("/init-admin")
def init_admin(
    db: Session = Depends(get_db),
    x_setup_token: str | None = Header(default=None),
):
    """Initialize default admin (only run once)"""
    if settings.ENV.lower() == "production":
        if not settings.INIT_SETUP_TOKEN or x_setup_token != settings.INIT_SETUP_TOKEN:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Not found",
            )

    if db.query(Admin).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin initialization is disabled after setup",
        )

    existing_admin = get_admin_by_email(db, settings.ADMIN_EMAIL)
    if existing_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin already initialized",
        )
    
    admin = create_admin(db, settings.ADMIN_EMAIL, settings.ADMIN_PASSWORD)
    return {
        "success": True,
        "message": "Admin initialized successfully",
        "admin": AdminResponse.from_orm(admin),
    }


@router.post("/logout")
def logout(response: Response):
    """Clear auth cookie."""
    _clear_auth_cookie(response)
    return {"success": True, "message": "Logged out"}


@router.get("/me", response_model=AdminResponse)
def get_me(current_admin: Admin = Depends(get_current_admin)):
    """Return current authenticated admin profile."""
    return current_admin
