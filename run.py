from pathlib import Path
import subprocess
import sys


BACKEND_DIR = Path(__file__).resolve().parent


def main() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:aplicacion",
            "--reload",
            "--host",
            "127.0.0.1",
            "--port",
            "8001",
        ],
        cwd=BACKEND_DIR,
        check=True,
    )


if __name__ == "__main__":
    main()
