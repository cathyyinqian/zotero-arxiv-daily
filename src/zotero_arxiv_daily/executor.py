from loguru import logger
from pyzotero import zotero
from omegaconf import DictConfig, ListConfig
from .utils import glob_match
from .retriever import get_retriever_cls
from .protocol import CorpusPaper
from functools import cache
from datetime import datetime
from pathlib import Path
from .reranker import get_reranker_cls
from .construct_email import render_email
from .translation import translate_selected_papers
from .utils import send_email
from openai import OpenAI
from tqdm import tqdm


def normalize_path_patterns(patterns: list[str] | ListConfig | None, config_key: str) -> list[str] | None:
    if patterns is None:
        return None

    if not isinstance(patterns, (list, ListConfig)):
        raise TypeError(
            f"config.zotero.{config_key} must be a list of glob patterns or null, "
            'for example ["2026/survey/**"]. Single strings are not supported.'
        )

    if any(not isinstance(pattern, str) for pattern in patterns):
        raise TypeError(f"config.zotero.{config_key} must contain only glob pattern strings.")

    return list(patterns)


class Executor:
    def __init__(self, config:DictConfig):
        self.config = config
        self.include_path_patterns = normalize_path_patterns(config.zotero.include_path, "include_path")
        self.ignore_path_patterns = normalize_path_patterns(config.zotero.ignore_path, "ignore_path")
        self.retrievers = {
            source: get_retriever_cls(source)(config) for source in config.executor.source
        }
        self.reranker = get_reranker_cls(config.executor.reranker)(config)
        self.openai_client = None
        if config.llm.get("enabled", True):
            self.openai_client = OpenAI(api_key=config.llm.api.key, base_url=config.llm.api.base_url)
    def fetch_zotero_corpus(self) -> list[CorpusPaper]:
        logger.info("Fetching zotero corpus")
        try:
            zot = zotero.Zotero(self.config.zotero.user_id, 'user', self.config.zotero.api_key)
            collections = zot.everything(zot.collections())
            corpus = zot.everything(zot.items(itemType='conferencePaper || journalArticle || preprint'))
        except Exception as error:
            # API exceptions may include a request URL and the response body.
            raise RuntimeError(f"Could not read the Zotero library ({type(error).__name__}).") from None
        collections = {c['key']:c for c in collections}
        corpus = [c for c in corpus if c['data']['abstractNote'] != '']
        roots = set(self.config.zotero.get('include_collection_keys') or [])
        if roots:
            @cache
            def selected(key):
                collection = collections.get(key)
                if not collection:
                    return False
                parent = collection['data']['parentCollection']
                return key in roots or (bool(parent) and selected(parent))

            corpus = [c for c in corpus if any(selected(key) for key in c['data']['collections'])]
        def get_collection_path(col_key:str) -> str:
            if p := collections[col_key]['data']['parentCollection']:
                return get_collection_path(p) + '/' + collections[col_key]['data']['name']
            else:
                return collections[col_key]['data']['name']
        for c in corpus:
            paths = [get_collection_path(col) for col in c['data']['collections']]
            c['paths'] = paths
        logger.info(f"Fetched {len(corpus)} zotero papers")
        return [CorpusPaper(
            title=c['data']['title'],
            abstract=c['data']['abstractNote'],
            added_date=datetime.strptime(c['data']['dateAdded'], '%Y-%m-%dT%H:%M:%SZ'),
            paths=c['paths']
        ) for c in corpus]
    
    def filter_corpus(self, corpus:list[CorpusPaper]) -> list[CorpusPaper]:
        if self.include_path_patterns:
            corpus = [
                c for c in corpus
                if any(
                    glob_match(path, pattern)
                    for path in c.paths
                    for pattern in self.include_path_patterns
                )
            ]
        if self.ignore_path_patterns:
            corpus = [
                c for c in corpus
                if not any(
                    glob_match(path, pattern)
                    for path in c.paths
                    for pattern in self.ignore_path_patterns
                )
            ]
        logger.info("Selected {} Zotero papers", len(corpus))
        return corpus

    
    def run(self, corpus: list[CorpusPaper] | None = None):
        if corpus is None:
            corpus = self.filter_corpus(self.fetch_zotero_corpus())
        if len(corpus) == 0:
            raise RuntimeError("No zotero papers found. Check your collection filters and ensure papers have abstracts.")
        all_papers = []
        for source, retriever in self.retrievers.items():
            logger.info(f"Retrieving {source} papers...")
            papers = retriever.retrieve_papers()
            if len(papers) == 0:
                logger.info(f"No {source} papers found")
                continue
            logger.info(f"Retrieved {len(papers)} {source} papers")
            all_papers.extend(papers)
        logger.info(f"Total {len(all_papers)} papers retrieved from all sources")
        reranked_papers = []
        if len(all_papers) > 0:
            logger.info("Reranking papers...")
            reranked_papers = self.reranker.rerank(all_papers, corpus)
            reranked_papers = reranked_papers[:self.config.executor.max_paper_num]
            if self.config.llm.get("enabled", True):
                logger.info("Generating TLDR and affiliations...")
                for p in tqdm(reranked_papers):
                    p.generate_tldr(self.openai_client, self.config.llm)
                    p.generate_affiliations(self.openai_client, self.config.llm)
            else:
                logger.info("LLM disabled; using existing summaries or paper abstracts.")
                for p in reranked_papers:
                    p.tldr = p.tldr or p.abstract
        elif not self.config.executor.send_empty:
            logger.info("No new papers found. No email will be sent.")
            return
        bilingual = self.config.email.get("bilingual", False)
        if bilingual and reranked_papers:
            translate_selected_papers(reranked_papers)
        email_content = render_email(reranked_papers, bilingual=bilingual)
        if self.config.executor.get("dry_run", False):
            output_path = Path(self.config.executor.get("output_path", "outputs/daily-preview.html")).expanduser()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(email_content, encoding="utf-8")
            logger.info(f"Preview saved to {output_path.resolve()}. No email was sent.")
            return
        logger.info("Sending email...")
        send_email(self.config, email_content)
        logger.info("Email sent successfully")
