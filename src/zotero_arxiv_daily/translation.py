"""Translate the selected public paper titles and abstracts on the runner."""
import re

from loguru import logger

from .protocol import Paper


MODEL_ID = "Helsinki-NLP/opus-mt-en-zh"
# Safetensors conversion by SFconvertbot in the publisher's repository (PR 26).
REVISION = "68e1208cb5c05563fa24b83785b660c65ba7b047"
CHUNK_TOKENS = 120
MAX_NEW_TOKENS = 384


def _translate(text, tokenizer, model):
    import torch

    translated = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text.strip()):
        ids = tokenizer.encode(sentence, add_special_tokens=False)
        for start in range(0, len(ids), CHUNK_TOKENS):
            source = ids[start:start + CHUNK_TOKENS] + [tokenizer.eos_token_id]
            with torch.inference_mode():
                output = model.generate(
                    input_ids=torch.tensor([source]),
                    attention_mask=torch.ones((1, len(source)), dtype=torch.long),
                    max_length=MAX_NEW_TOKENS + 1,
                )[0]
            if len(output) - 1 >= MAX_NEW_TOKENS:
                raise ValueError("Translation reached the output limit")
            part = tokenizer.decode(output, skip_special_tokens=True).strip()
            if not part:
                raise ValueError("Translation was empty")
            translated.append(part)
    return "".join(translated)


def translate_selected_papers(papers: list[Paper]) -> None:
    if not papers:
        return
    try:
        from huggingface_hub import snapshot_download
        from transformers import MarianMTModel, MarianTokenizer

        directory = snapshot_download(
            MODEL_ID, revision=REVISION, token=False,
            allow_patterns=["model.safetensors", "config.json", "generation_config.json",
                            "tokenizer_config.json", "vocab.json", "source.spm", "target.spm"],
        )
        tokenizer = MarianTokenizer.from_pretrained(directory, local_files_only=True)
        model = MarianMTModel.from_pretrained(
            directory, use_safetensors=True, local_files_only=True
        ).eval()
    except Exception as exc:
        logger.warning("Translation unavailable ({}). Sending original text.", type(exc).__name__)
        return

    for paper in papers:
        try:
            paper.title_zh = _translate(paper.title, tokenizer, model)
            paper.abstract_zh = _translate(paper.abstract, tokenizer, model)
        except Exception as exc:
            logger.warning("Incomplete paper translation ({}). Sending original text.", type(exc).__name__)
