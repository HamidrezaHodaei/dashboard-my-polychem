"""
ساخت (یا ارتقای) کاربر ادمین با دسترسی کامل.

کاری که این اسکریپت می‌کند (idempotent؛ اجرای چندباره امن است):
    1. نقش system `admin` را می‌سازد/پیدا می‌کند.
    2. تمام permissionهای REGISTRY (و placeholder سیستمی) را در جدول
       `permissions` می‌سازد و همه را @ GLOBAL به نقش admin می‌دهد؛
       یعنی اگر بعداً permission جدیدی به registry اضافه شود، با اجرای
       دوباره‌ی همین اسکریپت به ادمین هم داده می‌شود.
    3. کاربر را با رمز هش‌شده‌ی Argon2 (همان hash_password خود پروژه) می‌سازد.
       اگر کاربر از قبل وجود داشته باشد، فقط نقش admin به او اضافه می‌شود
       (رمزش تغییر نمی‌کند، مگر با --reset-password).
    4. نقش admin را از طریق `user_roles` به کاربر وصل می‌کند.

رمز عبور هرگز به‌صورت آرگومان خط فرمان گرفته نمی‌شود (در history شل می‌ماند).
یا به‌صورت تعاملی پرسیده می‌شود، یا از متغیر محیطی ADMIN_PASSWORD خوانده می‌شود.

استفاده:
    python scripts/create_admin.py --username admin --email admin@example.com --full-name "مدیر سیستم"

    # غیرتعاملی (CI / سرور):
    ADMIN_PASSWORD='...' python scripts/create_admin.py --username admin --email admin@example.com

    # ارتقای کاربر موجود به ادمین:
    python scripts/create_admin.py --username ali --email ali@example.com

    # ریست رمز کاربر موجود هم‌زمان با ارتقا:
    python scripts/create_admin.py --username admin --email admin@example.com --reset-password

پیش‌نیاز: `flask db upgrade` اجرا شده باشد.
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app.extensions import db
from app.core.users.models import User
from app.core.roles.models import Role
from app.core.authorization.models import UserRole
from app.core.auth.services import hash_password

from scripts.seed_roles_permissions import (
    seed_admin_global_grant,
    seed_registry_permissions_and_admin_grants,
)

MIN_PASSWORD_LENGTH = 8  # هم‌راستا با users/schemas.py


def _read_password() -> str:
    env_password = os.environ.get("ADMIN_PASSWORD")
    if env_password:
        password = env_password
    else:
        password = getpass.getpass("رمز عبور ادمین: ")
        if password != getpass.getpass("تکرار رمز عبور: "):
            sys.exit("خطا: دو رمز یکسان نیستند.")
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"خطا: رمز عبور باید حداقل {MIN_PASSWORD_LENGTH} کاراکتر باشد.")
    return password


def _get_or_create_admin_role() -> Role:
    role = db.session.query(Role).filter_by(name="admin").one_or_none()
    if role is None:
        role = Role(name="admin", display_name="Admin", is_system_role=True, is_active=True)
        db.session.add(role)
        db.session.flush()
        print("  created role       : admin")
    else:
        # اگر نقش قبلاً غیرفعال/soft-delete شده باشد، ادمین عملاً بی‌دسترسی می‌شود.
        if not role.is_active or role.deleted_at is not None:
            role.is_active = True
            role.deleted_at = None
            print("  re-activated role  : admin")
        else:
            print("  exists  role       : admin")
    return role


def run(args: argparse.Namespace) -> None:
    app = create_app(os.environ.get("FLASK_ENV", "development"))
    with app.app_context():
        user = (
            db.session.query(User)
            .filter((User.username == args.username) | (User.email == args.email))
            .first()
        )

        if user is not None and (user.username != args.username or user.email != args.email):
            sys.exit(
                "خطا: کاربری با این username یا email وجود دارد ولی مشخصات دیگرش با ورودی نمی‌خواند "
                f"(username={user.username!r}, email={user.email!r}). هر دو را دقیقاً مثل کاربر موجود بدهید."
            )

        password = None
        if user is None or args.reset_password:
            password = _read_password()

        print("Ensuring admin role + full permission set...")
        admin_role = _get_or_create_admin_role()
        roles_by_name = {"admin": admin_role}
        seed_admin_global_grant(roles_by_name)
        seed_registry_permissions_and_admin_grants(roles_by_name)

        if user is None:
            user = User(
                full_name=args.full_name,
                email=args.email,
                username=args.username,
                password_hash=hash_password(password),
                is_active=True,
            )
            db.session.add(user)
            db.session.flush()
            print(f"  created user       : {user.username}")
        else:
            print(f"  exists  user       : {user.username}")
            if args.reset_password:
                user.password_hash = hash_password(password)
                print("  password reset")
            if not user.is_active or user.deleted_at is not None:
                user.is_active = True
                user.deleted_at = None
                print("  re-activated user")

        link = (
            db.session.query(UserRole)
            .filter_by(user_id=user.id, role_id=admin_role.id)
            .first()
        )
        if link is None:
            db.session.add(UserRole(user_id=user.id, role_id=admin_role.id))
            print("  assigned role      : admin")
        else:
            print("  exists  assignment : admin")

        db.session.commit()
        print(f"Done. '{user.username}' is now admin with all permissions @ GLOBAL.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote an admin user with full permissions.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", default="مدیر سیستم")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="برای کاربر موجود هم رمز جدید بگیر و جایگزین کن.",
    )
    run(parser.parse_args())


if __name__ == "__main__":
    main()
