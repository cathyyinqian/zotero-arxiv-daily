from .base import BaseReranker, register_reranker
import logging
import warnings
import numpy as np
from loguru import logger
@register_reranker("local")
class LocalReranker(BaseReranker):
    def get_similarity_score(self, s1: list[str], s2: list[str]) -> np.ndarray:
        from sentence_transformers import SentenceTransformer
        if not self.config.executor.debug:
            from transformers.utils import logging as transformers_logging
            from huggingface_hub.utils import logging as hf_logging
    
            transformers_logging.set_verbosity_error()
            hf_logging.set_verbosity_error()
            logging.getLogger("sentence_transformers").setLevel(logging.ERROR)
            logging.getLogger("sentence_transformers.SentenceTransformer").setLevel(logging.ERROR)
            logging.getLogger("transformers").setLevel(logging.ERROR)
            logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
            logging.getLogger("huggingface_hub.utils._http").setLevel(logging.ERROR)
            warnings.filterwarnings("ignore", category=FutureWarning)

        model = self.config.reranker.local.model
        # Only this known model needs repository Python code; pin it to the tested snapshot.
        options = {}
        if model == "jinaai/jina-embeddings-v5-text-nano-retrieval":
            options = {"revision": "ac5d898c8d382b17167c33e5c8af644a3519b47d", "trust_remote_code": True}
        encoder = SentenceTransformer(model, **options)
        # Some CPU runners emulate BF16 slowly; keep the original model at FP32 on CPU.
        if encoder.device.type == "cpu":
            encoder.float()
        logger.info("Local embedding encoder: device={}, dtype={}", encoder.device, encoder.dtype)
        if self.config.reranker.local.encode_kwargs:
            encode_kwargs = self.config.reranker.local.encode_kwargs
        else:
            encode_kwargs = {}
        s1_feature = encoder.encode(s1,**encode_kwargs,show_progress_bar=True)
        s2_feature = encoder.encode(s2,**encode_kwargs,show_progress_bar=True)
        sim = encoder.similarity(s1_feature, s2_feature)
        return sim.numpy()
