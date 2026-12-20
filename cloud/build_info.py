"""Deterministic fingerprints of the Developer Cloud image's packaged inputs."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_FILES = (
    ".dockerignore", "Dockerfile", "module.xml", "cloud/build.sh",
    "cloud/build_info.py", "cloud/httpd-local.conf", "scripts/load_data.py",
)
APP_PATTERNS = (
    "src/**/*.cls", "sco/*.cls", "sco/*.json", "kpi/*.json",
    "python/basketguard_*.py", "dashboard/*.html", "dashboard/*.css",
    "dashboard/js/*.js", "dashboard/fonts/*.woff2", "dashboard/fonts/*.css",
)
SEED_FILES = ("weather/sample-open-meteo.json",)
SEED_PATTERNS = ("data/*.csv", "data/own/*.csv", "data/own/*.xml")


def selected_files(root, required, patterns):
    paths = {root / rel for rel in required}
    for pattern in patterns:
        matches = set(root.glob(pattern))
        if not matches:
            raise ValueError(f"No build inputs for {pattern}")
        paths.update(matches)
    for path in paths:
        rel = path.relative_to(root)
        if (not path.is_file() or path.is_symlink()
                or any((root / p).is_symlink() for p in rel.parents)):
            raise ValueError(f"Not a regular packaged file: {rel.as_posix()}")
    return sorted(paths, key=lambda p: p.relative_to(root).as_posix().encode("utf-8"))


def fingerprint(root, required, patterns):
    digest = hashlib.sha256()
    for path in selected_files(root, required, patterns):
        rel = path.relative_to(root).as_posix().encode("utf-8")
        file_hash = hashlib.sha256(path.read_bytes()).digest()
        digest.update(rel + b"\0" + file_hash)
    return digest.hexdigest()


def build_info(root):
    return {
        "schema": "basketguard-build-inputs-v1",
        "status": "available",
        "appInputsSha256": fingerprint(root, APP_FILES, APP_PATTERNS),
        "seedInputsSha256": fingerprint(root, SEED_FILES, SEED_PATTERNS),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print(json.dumps(build_info(args.root.resolve()), sort_keys=True))


if __name__ == "__main__":
    main()
