"""Read the submission from stdin and invoke Pytest inside the container."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> int:
    submission = json.load(sys.stdin)
    with TemporaryDirectory() as directory:
        workdir = Path(directory)
        (workdir / "candidate.py").write_text(submission["source"], encoding="utf-8")
        (workdir / "test_candidate.py").write_text(
            submission["tests"], encoding="utf-8"
        )
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "test_candidate.py",
            ],
            cwd=workdir,
            check=False,
        )
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
