"""Run each stage with only its own GitHub Actions secrets in the environment."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path

from hydra import compose, initialize_config_dir
from loguru import logger

from zotero_arxiv_daily.executor import Executor
from zotero_arxiv_daily.protocol import CorpusPaper
from zotero_arxiv_daily.utils import send_email


def run(stage, state_dir, config, preview=False):
    corpus_path = state_dir / "corpus.json"
    email_path = state_dir / "daily-preview.html"

    if stage == "prepare":
        state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        config.llm.enabled = False
        executor = Executor(config)
        papers = executor.filter_corpus(executor.fetch_zotero_corpus())
        if not papers:
            raise ValueError("No eligible Zotero papers")
        records = [{"abstract": p.abstract, "added_date": p.added_date.isoformat()} for p in papers]
        corpus_path.write_text(json.dumps(records), encoding="utf-8")
        return

    if stage == "render":
        records = json.loads(corpus_path.read_text(encoding="utf-8"))
        corpus_path.unlink()
        papers = [CorpusPaper(
            title="", paths=[], abstract=row["abstract"], added_date=datetime.fromisoformat(row["added_date"])
        ) for row in records]
        config.executor.dry_run = True
        config.executor.debug = preview
        config.executor.output_path = str(email_path)
        if preview:
            config.executor.max_paper_num = min(3, config.executor.max_paper_num)
        email_path.unlink(missing_ok=True)
        Executor(config).run(corpus=papers)
        return

    if not email_path.exists() and not config.executor.send_empty:
        logger.info("No digest to send")
        return
    send_email(config, email_path.read_text(encoding="utf-8"))
    logger.info("Email sent successfully")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["prepare", "render", "send"])
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    config_dir = Path(__file__).resolve().parents[1] / "config"
    try:
        with initialize_config_dir(config_dir=str(config_dir), version_base=None):
            config = compose(config_name="default")
        run(args.stage, Path(os.environ["RUNNER_TEMP"]) / "zotero-daily", config, args.preview)
    except Exception as exc:
        # Provider exception messages can contain private request or response data.
        logger.error("The {} stage failed ({})", args.stage, type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
