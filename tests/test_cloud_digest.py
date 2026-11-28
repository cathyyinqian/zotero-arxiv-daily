from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path

import pytest
import yaml

from scripts import cloud_digest
from zotero_arxiv_daily.protocol import CorpusPaper


def test_render_from_minimal_corpus_and_send(config, tmp_path, monkeypatch):
    paper = CorpusPaper(title="Private source title", paths=["Private folder"],
                        abstract="An abstract.", added_date=datetime(2026, 1, 2))
    monkeypatch.setattr(cloud_digest.Executor, "fetch_zotero_corpus", lambda self: [paper])
    cloud_digest.run("prepare", tmp_path, deepcopy(config))
    assert json.loads((tmp_path / "corpus.json").read_text()) == [
        {"abstract": "An abstract.", "added_date": "2026-01-02T00:00:00"}
    ]

    def unavailable(*args):
        pytest.fail("Render should neither read Zotero nor call SMTP")

    monkeypatch.setattr(cloud_digest.Executor, "fetch_zotero_corpus", unavailable)
    monkeypatch.setattr("zotero_arxiv_daily.executor.send_email", unavailable)
    from zotero_arxiv_daily.retriever import get_retriever_cls
    monkeypatch.setattr(get_retriever_cls("arxiv"), "retrieve_papers", lambda self: [])
    config.executor.send_empty = True
    cloud_digest.run("render", tmp_path, deepcopy(config))
    assert not (tmp_path / "corpus.json").exists()

    sent = []
    monkeypatch.setattr(cloud_digest, "send_email", lambda cfg, html: sent.append(html))
    cloud_digest.run("send", tmp_path, deepcopy(config))
    assert len(sent) == 1 and "今日无更新" in sent[0]


@pytest.mark.parametrize("name", ["test", "main"])
def test_cloud_credentials_are_step_scoped(name):
    path = Path(__file__).resolve().parents[1] / ".github/workflows" / f"{name}.yml"
    job = yaml.safe_load(path.read_text())["jobs"]["calculate-and-send"]
    steps = job["steps"]
    credentials = {"ZOTERO_KEY", "SENDER_PASSWORD", "ZOTERO_ID", "SENDER", "RECEIVER"}
    assert credentials.isdisjoint(job["env"])
    for step in steps:
        command = step.get("run", "")
        injected = credentials.intersection(step.get("env", {}))
        if command.endswith("cloud_digest.py prepare"):
            assert injected == {"ZOTERO_KEY", "ZOTERO_ID"}
        elif command.endswith("cloud_digest.py send"):
            assert name == "main"
            assert injected == {"SENDER_PASSWORD", "SENDER", "RECEIVER"}
        else:
            assert not injected
        if "actions/upload-artifact@" in step.get("uses", ""):
            assert step["if"] == "github.event.repository.private == true"
