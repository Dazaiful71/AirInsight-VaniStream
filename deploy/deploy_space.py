"""
Publish VaniStream to a Hugging Face Space (free Docker CPU tier).

Uploads the server code, web UI, Dockerfile and the prebuilt index (news_store.db + faiss_index.bin, which
are not in git) from the project root, and sets the Gemini key as a Space secret. The Space then builds the
Docker image itself.

    pip install huggingface_hub
    python deploy/deploy_space.py --space <your-hf-username>/vanistream

Authentication: run `hf auth login` once (or set HF_TOKEN). The Gemini key is read from GEMINI_API_KEY in
the environment or in .env; it is stored as a Space secret and never uploaded as a file.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# What the Space needs to build and run the server. Everything else (tests, eval, paper, audio,
# transcripts, training data) stays out.
FILES = ["Dockerfile", "requirements-server.txt", "news_store.db", "faiss_index.bin", ".env.example",
         "output/metadata.csv", "data/demo_articles.json"]
CODE_GLOBS = (".py",)
CODE_EXCLUDE = {"integration_test_live.py", "build_genre_training_data.py", "train_genre_classifier.py",
                "eval_genre.py", "eval_rag.py"}

SPACE_VARIABLES = {
    "VANI_PUBLIC_MODE": "1",
    "VANI_TRUST_PROXY": "1",
    "VANI_DATE_ANCHOR": "corpus",
    "VANI_CHAT_RATE_PER_MINUTE": "10",
    "VANI_CHAT_RATE_PER_DAY": "200",
    "VANI_CHAT_GLOBAL_PER_DAY": "1000",
    "GEMINI_MODEL": "gemini-flash-lite-latest",
}


def _read_env_file(key: str) -> str:
    path = os.path.join(ROOT, ".env")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip().startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _stage(dest: str) -> list[str]:
    """Copy the files the Space needs into `dest`; returns the relative paths."""
    staged = []
    for name in sorted(os.listdir(ROOT)):
        if name.endswith(CODE_GLOBS) and name not in CODE_EXCLUDE and not name.startswith("test_"):
            staged.append(name)
    staged += FILES
    for rel in staged:
        src = os.path.join(ROOT, rel)
        if not os.path.isfile(src):
            raise SystemExit(f"Missing {rel}. Build the index first (see README, Setup step 3).")
        os.makedirs(os.path.dirname(os.path.join(dest, rel)) or dest, exist_ok=True)
        shutil.copy2(src, os.path.join(dest, rel))
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(dest, "static"))
    shutil.copy2(os.path.join(ROOT, "deploy", "space_README.md"), os.path.join(dest, "README.md"))
    return staged + ["static/", "README.md"]


def _snapshot_db(dest: str) -> None:
    """Copy the database with SQLite's backup API, so a server running locally cannot leave it half-written."""
    src = sqlite3.connect(os.path.join(ROOT, "news_store.db"))
    out = sqlite3.connect(os.path.join(dest, "news_store.db"))
    with out:
        src.backup(out)
    src.close()
    out.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--space", required=True, help="Space id, e.g. your-username/vanistream")
    ap.add_argument("--private", action="store_true", help="Create the Space as private")
    ap.add_argument("--dry-run", action="store_true", help="Stage the files and list them; upload nothing")
    args = ap.parse_args()

    from huggingface_hub import HfApi  # imported here so --help works without it

    with tempfile.TemporaryDirectory() as tmp:
        files = _stage(tmp)
        _snapshot_db(tmp)
        size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(tmp) for f in fs)
        print(f"Staged {len(files)} entries, {size / 1e6:.1f} MB")
        if args.dry_run:
            for f in files:
                print("  ", f)
            return 0

        api = HfApi()
        user = api.whoami()["name"]
        print(f"Signed in to Hugging Face as {user}")
        api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
        for k, v in SPACE_VARIABLES.items():
            api.add_space_variable(args.space, k, v)
        key = os.environ.get("GEMINI_API_KEY") or _read_env_file("GEMINI_API_KEY")
        if key:
            api.add_space_secret(args.space, "GEMINI_API_KEY", key)
            print("GEMINI_API_KEY stored as a Space secret")
        else:
            print("No GEMINI_API_KEY found: the Space will answer with direct quotes (extractive mode)")
        api.upload_folder(repo_id=args.space, repo_type="space", folder_path=tmp,
                          commit_message="Deploy VaniStream", delete_patterns=["*.py", "static/*"])
    print(f"Uploaded. The Space builds now: https://huggingface.co/spaces/{args.space}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
