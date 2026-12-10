"""Run records: everything needed to re-score or reproduce a run.

evals/runs/<run_id>/
  manifest.json      git commit (+ whether the tree was dirty), dataset
                     hash, prompt hash, model ids, limits, spend, status
  transcripts.jsonl  one line per case attempt: the input, every tool call
                     with arguments and output, the final reply, tokens,
                     billed cost, providers, latency, errors
  scores.json        written by evals.score - re-creatable at no cost
  report.md          likewise

Runs are git-ignored (they are large and contain only synthetic data);
the reports that matter are copied to evals/reports/ and committed.
"""

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parent / "runs"
REPO_ROOT = Path(__file__).resolve().parent.parent


def new_run_id(suite: str, split: str, model_tag: str | None = None) -> str:
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{suite}-{split}"
    if model_tag:
        # The model's own name, made filename-safe: runs of a candidate model
        # are told apart at a glance.
        run_id += "-" + re.sub(r"[^a-z0-9.]+", "-", model_tag.rsplit("/", 1)[-1].lower()).strip("-")
    return run_id


def git_state() -> dict:
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                                  check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None

    status = git("status", "--porcelain")
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(status),
            "dirty_files": len(status.splitlines()) if status else 0}


def prompt_hash() -> str:
    """Hash of every instruction text the models under test see."""
    from app.agent import READ_ONLY_NOTICE, create_operations_agent
    from app.workflows.reasoners import ANALYST_INSTRUCTIONS

    chat = create_operations_agent(mcp_server=None, model="unused").instructions
    digest = hashlib.sha256("\n\x00".join([chat, READ_ONLY_NOTICE, ANALYST_INSTRUCTIONS]).encode())
    return digest.hexdigest()[:16]


class RunRecorder:
    def __init__(self, run_id: str, manifest: dict):
        self.dir = RUNS_DIR / run_id
        self.dir.mkdir(parents=True, exist_ok=False)
        self.manifest = {"run_id": run_id, "status": "running",
                         "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"), **manifest}
        self._write_manifest()
        self._transcripts = self.dir / "transcripts.jsonl"

    def add(self, transcript: dict) -> None:
        with self._transcripts.open("a", encoding="utf-8") as out:
            out.write(json.dumps(transcript, default=str) + "\n")

    def finish(self, status: str, **extra) -> None:
        self.manifest.update(status=status, finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"), **extra)
        self._write_manifest()

    def _write_manifest(self) -> None:
        (self.dir / "manifest.json").write_text(json.dumps(self.manifest, indent=2), encoding="utf-8")


def load_run(run_dir: Path) -> tuple[dict, list[dict]]:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    path = run_dir / "transcripts.jsonl"
    transcripts = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if path.exists() else []
    return manifest, transcripts
