"""Create the capstone ZIP from an explicit allowlist.

build_package sanitizes the submission name and includes application source,
tests, the evaluator-facing README, Docker files/locks, curated artifacts, and
public configuration examples. Workspace-only developer documentation is not
included. It excludes .env, virtual environments, runtime state, and caches.
main provides the --name/--output command-line interface; inspect each archive
before sharing it.

BEGINNER NOTES
--------------
Run it with:   python -m support_agent.package --name "Your Name"

"Allowlist" vs "blocklist": instead of listing files to EXCLUDE (easy to
forget one, e.g. your .env with the API key), we list exactly what to
INCLUDE. Anything not on the list is automatically left out. Safer.
"""

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile  # build .zip files; DEFLATED = compressed

from support_agent.config import ROOT


def build_package(name: str, output: Path, root: Path = ROOT) -> Path:
    """Create a named submission ZIP from the explicit source/document allowlist."""
    # Replace every run of unsafe characters with "_":
    # "Test Student!" -> "Test_Student_" -> strip("_") -> "Test_Student".
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    if not safe_name:
        raise ValueError("Provide a submission name")
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"Capstone_Project_{safe_name}.zip"  # `/` joins paths

    # 1) Individual files at the project root.
    paths = [root / filename for filename in ("README.md", "Dockerfile", ".dockerignore", "app.py", "pyproject.toml", "requirements.txt", "requirements.lock", "requirements-linux.lock", ".env.example", ".streamlit/config.toml")]
    # 2) Whole folders, but only files with the listed extensions.
    #    rglob("*") walks the folder recursively (all sub-folders too).
    for directory, extensions in (("support_agent", {".py"}), ("tests", {".py"}), ("artifacts", {".md", ".json", ".png", ".txt"}), ("screenshots", {".png"})):
        paths.extend(path for path in (root / directory).rglob("*") if path.suffix in extensions and "__pycache__" not in path.parts)

    # "w" = write a new zip. set() removes duplicates, sorted() = stable order.
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for path in sorted(set(paths)):
            # Skip missing files and symlinks (a link could point outside the
            # project and leak other files).
            if path.is_file() and not path.is_symlink():
                # Second argument = name inside the zip, relative to root and
                # with forward slashes (as_posix) so it works on any OS.
                package.write(path, path.relative_to(root).as_posix())
    return archive


def main() -> None:
    """Parse the submission name and create the final ZIP archive."""
    parser = argparse.ArgumentParser(description="Package source and curated synthetic evidence; excludes credentials and runtime logs.")
    parser.add_argument("--name", required=True)
    # type=Path converts the typed text into a Path object automatically.
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    arguments = parser.parse_args()
    print(build_package(arguments.name, arguments.output))


if __name__ == "__main__":
    main()
