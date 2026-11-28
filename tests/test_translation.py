"""Exercise input and output boundaries without downloading model weights."""
from types import SimpleNamespace

import pytest
import torch

from zotero_arxiv_daily.translation import CHUNK_TOKENS, MAX_NEW_TOKENS, _translate


def test_long_sentence_keeps_the_last_source_token():
    source_ids = list(range(1, 2 * CHUNK_TOKENS + 12))
    observed = []
    tokenizer = SimpleNamespace(eos_token_id=0, encode=lambda text, **kw: source_ids,
                                decode=lambda tokens, **kw: "译")

    def generate(input_ids, **kwargs):
        observed.extend(input_ids.tolist()[0][:-1])
        return torch.tensor([[0, 1, 0]])

    assert _translate("long sentence", tokenizer, SimpleNamespace(generate=generate)) == "译译译"
    assert observed == source_ids


def test_output_at_limit_is_treated_as_incomplete():
    tokenizer = SimpleNamespace(eos_token_id=0, encode=lambda text, **kw: [42])
    model = SimpleNamespace(generate=lambda **kw: torch.zeros((1, MAX_NEW_TOKENS + 1)))
    with pytest.raises(ValueError, match="reached the output limit"):
        _translate("example", tokenizer, model)
