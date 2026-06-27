"""Create the local PostgreSQL role/database, migrate it, and seed pincodes."""

import argparse
import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.seed_pincodes import seed_pincodes


def update_env(database_url: str) -> None:
    env_path = ROOT / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    current = {
        line.split("=", 1)[0]: line.split("=", 1)[1]
        for line in lines
        if "=" in line and not line.lstrip().startswith("#")
    }
    values = {
        "DATABASE_URL": database_url,
        "SECRET_KEY": current.get("SECRET_KEY") or secrets.token_urlsafe(32),
        "REDIS_URL": "redis://localhost:6379/0",
        "CELERY_BROKER_URL": "redis://localhost:6379/0",
        "CELERY_RESULT_BACKEND": "redis://localhost:6379/0",
        "CELERY_TASK_ALWAYS_EAGER": "true",
    }
    existing_keys = {line.split("=", 1)[0] for line in lines if "=" in line and not line.lstrip().startswith("#")}
    output = []
    for line in lines:
        key = line.split("=", 1)[0] if "=" in line else ""
        output.append(f"{key}={values[key]}" if key in values else line)
    output.extend(f"{key}={value}" for key, value in values.items() if key not in existing_keys)
    env_path.write_text("\n".join(output) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--admin-user", default="postgres")
    parser.add_argument("--admin-database", default="postgres")
    parser.add_argument("--app-user", default="surefy")
    parser.add_argument("--app-database", default="surefy_pulse")
    parser.add_argument("--skip-seed", action="store_true")
    args = parser.parse_args()

    admin_password = os.getenv("PGADMIN_PASSWORD") or getpass.getpass(
        f"PostgreSQL password for {args.admin_user}: "
    )
    app_password = secrets.token_hex(20)

    try:
        connection = psycopg.connect(
            host=args.host,
            port=args.port,
            dbname=args.admin_database,
            user=args.admin_user,
            password=admin_password,
            autocommit=True,
        )
    except psycopg.Error as exc:
        raise SystemExit(f"Could not log in as PostgreSQL administrator: {exc}") from exc

    with connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (args.app_user,))
        role_exists = cursor.fetchone() is not None
        statement = "ALTER ROLE {} WITH LOGIN PASSWORD {}" if role_exists else "CREATE ROLE {} LOGIN PASSWORD {}"
        cursor.execute(
            sql.SQL(statement).format(sql.Identifier(args.app_user), sql.Literal(app_password))
        )

        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (args.app_database,))
        database_exists = cursor.fetchone() is not None
        if not database_exists:
            cursor.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(args.app_database), sql.Identifier(args.app_user)
                )
            )
        else:
            cursor.execute(
                sql.SQL("ALTER DATABASE {} OWNER TO {}").format(
                    sql.Identifier(args.app_database), sql.Identifier(args.app_user)
                )
            )

    encoded_password = quote_plus(app_password)
    database_url = (
        f"postgresql+psycopg://{args.app_user}:{encoded_password}@"
        f"{args.host}:{args.port}/{args.app_database}"
    )
    update_env(database_url)
    child_env = os.environ.copy()
    child_env["DATABASE_URL"] = database_url

    print("Applying database migrations...")
    subprocess.run(
        [sys.executable, "-m", "flask", "--app", "run.py", "db", "upgrade"],
        cwd=ROOT,
        env=child_env,
        check=True,
    )

    if not args.skip_seed:
        with psycopg.connect(database_url.replace("postgresql+psycopg://", "postgresql://", 1)) as app_connection:
            with app_connection.cursor() as cursor:
                cursor.execute("SELECT count(*) FROM pincode_lookup")
                pincode_rows = cursor.fetchone()[0]
        if pincode_rows:
            print(f"Pincode lookup already contains {pincode_rows:,} rows; skipping seed.")
        else:
            print("Seeding pincode lookup (this can take a minute)...")
            result = seed_pincodes(database_url, ROOT / "pincode.csv")
            print(f"Loaded {result.inserted_rows:,} pincode rows.")

    print("PostgreSQL setup complete. Configuration was written to .env.")
    print("Next run: flask --app run.py doctor")


if __name__ == "__main__":
    main()
