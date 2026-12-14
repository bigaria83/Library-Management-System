"""Flask CLI commands for database maintenance."""
from __future__ import annotations

import click
from flask import Flask


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db():
        """Create all tables and load demo data if the database is empty."""
        from .seed import seed_database

        seed_database(reset=False)
        click.echo("Database initialised.")

    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Drop all tables before seeding.")
    def seed(reset: bool):
        """Populate the database with sample categories, books and users."""
        from .seed import seed_database

        seed_database(reset=reset)
        click.echo("Demo data loaded.")

    @app.cli.command("reset-db")
    @click.confirmation_option(prompt="This will delete every record. Continue?")
    def reset_db():
        """Drop and recreate the schema, then reload demo data."""
        from .seed import seed_database

        seed_database(reset=True)
        click.echo("Database reset.")

    @app.cli.command("list-routes")
    def list_routes():
        """Print every registered URL rule (handy during development)."""
        for rule in sorted(app.url_map.iter_rules(), key=lambda r: str(r)):
            methods = ",".join(sorted(rule.methods - {"HEAD", "OPTIONS"}))
            click.echo(f"{str(rule):45s} {methods:15s} {rule.endpoint}")
