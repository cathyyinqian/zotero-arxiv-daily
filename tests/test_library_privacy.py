from io import StringIO

import pytest
from loguru import logger

from tests.canned_responses import make_stub_zotero_client
from zotero_arxiv_daily.executor import Executor


def test_collection_keys_include_root_descendants_and_mixed_filings(config, monkeypatch):
    collections = [
        {"key": key, "data": {"name": f"Private-{key}", "parentCollection": parent}}
        for key, parent in [("a", False), ("b", "a"), ("c", "b"), ("d", False)]
    ]
    filings = [["a"], ["c", "d"], ["d"], []]
    items = [{"data": {
        "title": f"Private paper {index}", "dateAdded": "2026-11-21T03:04:05Z",
        "abstractNote": "Private abstract", "collections": keys,
    }} for index, keys in enumerate(filings)]
    client = make_stub_zotero_client(collections=collections, items=items)
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *args: client)
    config.zotero.include_collection_keys = ["a"]
    config.zotero.include_path = ["Private-a", "Private-a/**"]
    config.zotero.ignore_path = ["Private-excluded"]
    executor = Executor(config)
    log = StringIO()
    sink = logger.add(log)
    try:
        selected = executor.filter_corpus(executor.fetch_zotero_corpus())
    finally:
        logger.remove(sink)
    assert [p.title for p in selected] == ["Private paper 0", "Private paper 1"]
    assert "Private" not in log.getvalue()


def test_cloud_failures_do_not_print_remote_response(config, monkeypatch, capsys):
    from zotero_arxiv_daily import main

    def fail(_):
        raise OSError("Private mailbox and response")

    monkeypatch.setattr(Executor, "run", fail)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(SystemExit) as exc:
        main.main.__wrapped__(config)
    assert exc.value.code == 1
    out, err = capsys.readouterr()
    assert "OSError" in out
    assert "Private mailbox" not in out + err
