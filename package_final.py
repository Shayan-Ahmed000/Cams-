"""
Build the clean CAMS submission zip.

    python package_final.py                       # -> ..\\cams-final-ready.zip (next to the project folder)
    python package_final.py --out C:\\path\\x.zip

Excluded: venv/.venv/env, node_modules, __pycache__, .pytest_cache, .git, IDE folders, dist/build,
real .env files (only *.example are kept), *.pyc, *.bak, *.trial_bak, *.db/*.sqlite/*.dump, logs, other zips, one-off patch scripts.
A possible secret in any text file makes the build FAIL (exit 1). database/*.sql (schema + demo snapshot) are source files and stay.
Entries use forward slashes (zip standard), so the archive also opens on Linux/macOS.
Afterwards the zip is re-opened and verified, and obvious secret patterns are reported.
"""
import argparse
import fnmatch
import re
import sys
import zipfile
from pathlib import Path

EXCLUDE_DIRS = {"venv", ".venv", "env", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache",
                ".git", ".idea", ".vscode", "dist", "build", ".vite", "htmlcov"}
EXCLUDE_NAME_GLOBS = ["*.pyc", "*.pyo", "*.bak", "*.trial_bak", "*.log", "*.zip", "*.orig", "*.rej", "*.tmp",
                      ".coverage", ".DS_Store", "Thumbs.db", "*.pem", "*.key",
                      "*.db", "*.sqlite", "*.sqlite3", "*.dump", "*.sql.gz", "*.sql.bak",
                      "round2_patch.py", "round3_patch.py", "apply_fix*.py", "fix_seed_indent.py", "patch_seed.py"]
SECRET_PATTERNS = {
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "Google client secret": re.compile(r"GOCSPX-[A-Za-z0-9_-]{10,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "Anthropic/OpenAI style key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "Gmail app password (16 letters)": re.compile(r"(?im)^[ \t]*SMTP_PASSWORD[ \t]*=[ \t]*[\"']?[a-z]{4}\s?[a-z]{4}\s?[a-z]{4}\s?[a-z]{4}[\"']?[ \t]*$"),
    "real-looking secret assignment": re.compile(
        r"(?im)^\s*(?:JWT_SECRET_KEY|SANDBOX_CALLBACK_SECRET|MYSQL_PASSWORD|SMTP_PASSWORD)[ \t]*=[ \t]*"
        r"(?![\"']?(?:<|replace|change|your|long-random|output|app-password|$))[\"']?[^\s#<\"']{12,}"),
}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".ps1", ".sql",
                 ".js", ".jsx", ".html", ".css", ".example", ""}


def is_real_env_file(name: str) -> bool:
    return (name == ".env" or name.startswith(".env.")) and not name.endswith(".example")


def excluded(rel: Path) -> bool:
    if any(part in EXCLUDE_DIRS for part in rel.parts[:-1]):
        return True
    name = rel.name
    return is_real_env_file(name) or any(fnmatch.fnmatch(name, g) for g in EXCLUDE_NAME_GLOBS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    out = Path(args.out).resolve() if args.out else root.parent / "cams-final-ready.zip"
    if root in out.parents:
        print("Refusing to write the zip inside the project folder.")
        return 2
    if not (root / "backend" / "app").is_dir():
        print(f"{root} does not look like the CAMS project root (backend\\app missing).")
        return 2

    files = sorted(p for p in root.rglob("*") if p.is_file() and not excluded(p.relative_to(root)))
    findings = []
    out.parent.mkdir(parents=True, exist_ok=True)
    top = root.name
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in files:
            rel = p.relative_to(root)
            zf.write(p, f"{top}/{rel.as_posix()}")
            if p.suffix.lower() in TEXT_SUFFIXES and p.stat().st_size < 2_000_000:
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for label, rx in SECRET_PATTERNS.items():
                    if rx.search(text):
                        findings.append(f"{rel.as_posix()}: looks like a {label}")

    # ---- verify the finished archive ----
    bad = []
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None, "zip is corrupt"
        names = zf.namelist()
        for n in names:
            parts = n.split("/")
            if "\\" in n or any(x in EXCLUDE_DIRS for x in parts[:-1]) or is_real_env_file(parts[-1]) \
                    or parts[-1].endswith((".pyc", ".bak", ".trial_bak")):
                bad.append(n)
    print(f"Zip      : {out}")
    print(f"Files    : {len(names)}   Size: {out.stat().st_size / 1_048_576:.1f} MB")
    print(f"Excluded : dirs {sorted(EXCLUDE_DIRS)}, real .env files, *.pyc/*.bak/*.trial_bak, patch scripts")
    for f in findings:
        print("SECRET?  :", f)
    if findings:
        print("FAILED   : possible secrets found in the archive - remove them, rotate them (SECURITY_ROTATION.md) and rebuild.")
        return 1
    if bad:
        print("FAILED   : forbidden entries in the archive:", *bad[:10], sep="\n  ")
        return 1
    print("Verified : no venv / node_modules / __pycache__ / .pytest_cache / .git / .env / backups in the archive.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
