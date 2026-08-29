"""Local embedding-based ranker using sentence-transformers.

Provides a simple API to embed resume text and job descriptions and
return jobs ranked by semantic similarity.

Usage:
    from embedding_ranker import EmbeddingRanker
    ranker = EmbeddingRanker()
    top = ranker.rank_jobs_for_resume(resume_text, jobs, top_k=5)

This is intentionally lightweight to avoid external API costs.
"""
from __future__ import annotations

from typing import List, Dict, Any
import numpy as np

try:
    from sentence_transformers import SentenceTransformer
except Exception as e:
    raise ImportError("sentence-transformers is required. Run: pip install -r requirements.txt") from e


class EmbeddingRanker:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        """Load the local sentence-transformers model (small and fast)."""
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        """Encode a list of texts into a (n_texts, dim) numpy array."""
        if not texts:
            return np.empty((0, self.model.get_sentence_embedding_dimension()))
        embs = self.model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return embs

    def rank_jobs_for_resume(self, resume_text: str, jobs: List[Dict[str, Any]], top_k: int = 5) -> List[Dict[str, Any]]:
        """Return the top_k jobs sorted by semantic similarity to the resume.

        Each returned job dict is augmented with `semantic_score` (0..1).
        """
        if not jobs:
            return []

        # Prepare texts
        job_texts = []
        for job in jobs:
            text = job.get("full_description") or job.get("description_snippet") or job.get("title") or ""
            # include company and title for better context
            meta = f"{job.get('title','')} {job.get('company','')}"
            job_texts.append(meta + "\n" + text)

        resume_emb = self.embed_texts([resume_text])
        job_embs = self.embed_texts(job_texts)

        if resume_emb.size == 0 or job_embs.size == 0:
            return []

        resume_v = resume_emb[0]
        # cosine similarity
        job_norms = np.linalg.norm(job_embs, axis=1) * (np.linalg.norm(resume_v) + 1e-12)
        sims = (job_embs @ resume_v) / (job_norms + 1e-12)

        # Normalize to 0..1
        sims = (sims - sims.min()) / (sims.max() - sims.min() + 1e-12)

        results = []
        for job, score in zip(jobs, sims.tolist()):
            j = dict(job)  # shallow copy
            j["semantic_score"] = float(score)
            results.append(j)

        results.sort(key=lambda x: x["semantic_score"], reverse=True)
        return results[:top_k]


if __name__ == "__main__":
    print("EmbeddingRanker module - import and call from your agent.\nRun `pip install -r requirements.txt` first.")
