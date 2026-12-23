"""Idempotent CLI seeder for the initial platform company and `super_admin` user.

Usage:
    python -m app.db.seed
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.db.tables import Company, User


def seed_initial_admin(db: Session, settings: Settings | None = None) -> tuple[Company, User, bool]:
    """Ensure the bootstrap tenant company and initial super_admin exist.

    Returns (company, admin_user, created_admin_flag). Safe to run repeatedly.
    """
    cfg = settings or get_settings()

    company = db.scalar(select(Company).where(Company.company_id == cfg.bootstrap_company_id))
    if company is None:
        company = Company(
            company_id=cfg.bootstrap_company_id,
            name=cfg.bootstrap_company_name,
            status="active",
            config={},
        )
        db.add(company)
        db.flush()

    admin_email = cfg.bootstrap_admin_email.strip().lower()
    user = db.scalar(select(User).where(User.email == admin_email))
    created_admin = False
    if user is None:
        raw_pw = cfg.bootstrap_admin_password.get_secret_value()
        if cfg.app_env in {"staging", "production"} and (
            raw_pw == "ChangeMeNow!123" or len(raw_pw) < 16
        ):
            raise RuntimeError(
                "Refusing to seed super_admin with default or weak password in production. "
                "Set BOOTSTRAP_ADMIN_PASSWORD (>= 16 chars) before initial seeding."
            )
        user = User(
            company_id=company.company_id,
            email=admin_email,
            full_name=cfg.bootstrap_admin_name,
            password_hash=hash_password(raw_pw),
            role="super_admin",
            is_active=True,
        )
        db.add(user)
        created_admin = True

    db.commit()
    db.refresh(company)
    db.refresh(user)
    return company, user, created_admin


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        company, user, created = seed_initial_admin(db)
        status = "created" if created else "already exists"
        print(
            f"[NexusIQ Seed] Company='{company.company_id}' | "
            f"Super Admin='{user.email}' ({status})"
        )


if __name__ == "__main__":
    main()
