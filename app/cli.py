from pathlib import Path

import click
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from scripts.seed_pincodes import seed_pincodes


def register_cli(app):
    @app.cli.command("doctor")
    def doctor_command():
        """Check PostgreSQL, schema, pincode seed, and Redis connectivity."""
        database_url = make_url(app.config["SQLALCHEMY_DATABASE_URI"]).render_as_string(hide_password=True)
        click.echo(f"Database: {database_url}")
        failures = []
        try:
            version = db.session.execute(text("SELECT version()")) .scalar_one()
            tables = db.session.execute(
                text(
                    "SELECT to_regclass('master_contacts'), to_regclass('pincode_lookup'), "
                    "to_regclass('upload_jobs')"
                )
            ).one()
            if not all(tables):
                failures.append("database schema is missing; run: flask --app run.py db upgrade")
            pincode_count = 0
            if tables[1]:
                pincode_count = db.session.execute(text("SELECT count(*) FROM pincode_lookup")).scalar_one()
            click.echo(f"  PostgreSQL: OK ({version.split(',')[0]})")
            click.echo(f"  Schema: {'OK' if all(tables) else 'MISSING'}")
            click.echo(f"  Pincode rows: {pincode_count:,}")
            if tables[1] and not pincode_count:
                failures.append("pincode lookup is empty; run: flask --app run.py seed-pincodes")
        except SQLAlchemyError:
            db.session.rollback()
            click.echo("  PostgreSQL: FAILED")
            failures.append("PostgreSQL login failed; run: python scripts/setup_local.py")

        if app.config["CELERY_TASK_ALWAYS_EAGER"]:
            click.echo("Redis: SKIPPED (local synchronous processing mode)")
        else:
            try:
                redis_client = Redis.from_url(
                    app.config["REDIS_URL"], socket_connect_timeout=0.5, socket_timeout=0.5
                )
                redis_client.ping()
                click.echo("Redis: OK")
            except RedisError:
                click.echo("Redis: FAILED")
                failures.append("Redis is not running; processing workers cannot start")

        if failures:
            raise click.ClickException(" | ".join(failures))
        click.echo("All required services are ready.")

    @app.cli.command("seed-pincodes")
    @click.option(
        "--csv-path",
        type=click.Path(path_type=Path, exists=True, dir_okay=False),
        default=Path("pincode.csv"),
        show_default=True,
    )
    @click.option("--replace", is_flag=True, help="Replace existing lookup rows.")
    def seed_pincodes_command(csv_path: Path, replace: bool):
        """Bulk-load the provided India Post pincode CSV."""
        result = seed_pincodes(app.config["SQLALCHEMY_DATABASE_URI"], csv_path, replace)
        click.echo(
            f"Loaded {result.inserted_rows:,} rows; "
            f"rejected {result.rejected_rows:,} rows with invalid pincodes."
        )
