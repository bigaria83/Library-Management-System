"""Entry point for the Library Management System.

Usage:
    python run.py            # start the development server
    python run.py --init     # create tables and load demo data, then exit
    python run.py --reset    # drop everything, recreate tables and load demo data
"""
import os
import sys

from app import create_app

app = create_app(os.environ.get("FLASK_CONFIG", "development"))


def main() -> None:
    args = set(sys.argv[1:])
    if "--reset" in args:
        from app.seed import seed_database

        with app.app_context():
            seed_database(reset=True)
        print("Database reset and seeded successfully.")
        return
    if "--init" in args:
        from app.seed import seed_database

        with app.app_context():
            seed_database(reset=False)
        print("Database initialised and seeded successfully.")
        return

    # Make sure schema + demo data exist on a fresh checkout.
    from app.seed import ensure_database

    with app.app_context():
        ensure_database()

    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=app.config.get("DEBUG", False),
        use_reloader=app.config.get("DEBUG", False),
    )


if __name__ == "__main__":
    main()
