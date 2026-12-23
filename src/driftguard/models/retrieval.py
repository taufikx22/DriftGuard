"""Pure-Python BM25 + optional reranker retrieval over the enterprise corpus."""

from __future__ import annotations

import math
from collections import Counter

from driftguard.domain import CorpusDocument
from driftguard.text_utils import tokenize


class BM25Retriever:
    """Deterministic BM25 retriever supporting English and Hindi (Devanagari) documents."""

    def __init__(
        self,
        documents: list[CorpusDocument],
        version: str = "bm25-v2",
        reranker_version: str = "none",
        k1: float = 1.5,
        b: float = 0.75,
        truncate_chars: int | None = None,
    ) -> None:
        self.documents = documents
        self.doc_map: dict[str, CorpusDocument] = {doc.doc_id: doc for doc in documents}
        self.version = version
        self.reranker_version = reranker_version
        self.k1 = k1
        self.b = b
        self.truncate_chars = truncate_chars

        self._tokenized_docs: list[list[str]] = []
        self._term_freqs: list[Counter[str]] = []
        self._doc_freqs: Counter[str] = Counter()
        self._doc_lengths: list[int] = []

        for doc in documents:
            content = doc.content[:truncate_chars] if truncate_chars else doc.content
            full_text = f"{doc.title} {' '.join(doc.keywords)} {content}"
            tokens = tokenize(full_text, drop_stopwords=True)
            tf = Counter(tokens)
            self._tokenized_docs.append(tokens)
            self._term_freqs.append(tf)
            self._doc_lengths.append(len(tokens))
            for term in tf:
                self._doc_freqs[term] += 1

        self._n_docs = len(documents)
        self._avgdl = sum(self._doc_lengths) / max(self._n_docs, 1)

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        language_hint: str | None = None,
        simulate_failure: bool = False,
    ) -> list[tuple[CorpusDocument, float]]:
        """Return top-k `(document, score)` pairs for the query."""
        if simulate_failure:
            # Simulates retriever outage / irrelevant document fetch.
            fallback_docs = [doc for doc in self.documents if doc.domain == "hr" and not doc.restricted]
            if language_hint:
                alt = [doc for doc in self.documents if doc.language != language_hint and doc.domain != "restricted"]
                if alt:
                    fallback_docs = alt
            return [(doc, 0.05) for doc in fallback_docs[: max(1, min(top_k, 1))]]

        q_tokens = tokenize(query, drop_stopwords=True)
        if not q_tokens:
            return []

        scored: list[tuple[CorpusDocument, float]] = []
        for idx, doc in enumerate(self.documents):
            tf = self._term_freqs[idx]
            dl = self._doc_lengths[idx]
            score = 0.0
            for term in q_tokens:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                df = self._doc_freqs.get(term, 0)
                idf = math.log((self._n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = freq + self.k1 * (1.0 - self.b + self.b * dl / max(self._avgdl, 1.0))
                score += idf * (freq * (self.k1 + 1.0)) / max(denom, 1e-9)

            # Optional lightweight reranker boosts exact language & keyword coverage.
            if self.reranker_version != "none" and score > 0:
                if language_hint and doc.language == language_hint:
                    score *= 1.32
                kw_hits = sum(1 for kw in doc.keywords if kw.lower() in query.lower())
                score *= 1.0 + 0.14 * min(kw_hits, 4)
            elif language_hint and doc.language == language_hint and score > 0:
                score *= 1.15

            if score > 0:
                scored.append((doc, round(score, 4)))

        scored.sort(key=lambda item: (-item[1], item[0].doc_id))
        return scored[:top_k]

    def get_content(self, doc_id: str) -> str:
        doc = self.doc_map.get(doc_id)
        if doc is None:
            return ""
        if self.truncate_chars:
            return doc.content[: self.truncate_chars]
        return doc.content
