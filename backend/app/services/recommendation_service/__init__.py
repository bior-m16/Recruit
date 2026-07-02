"""Recommendation service.

Deliberately isolated behind this package boundary: core app code only ever
imports `refresh_recommendations`, `get_recommendations`, `answer` (assistant)
and the digest jobs. The v1 engine is rules/keyword-scoring based; swapping in
an embeddings- or LLM-backed engine means reimplementing engine.py behind the
same three functions, with the job_recommendations cache table unchanged.
"""
from .engine import get_recommendations, refresh_recommendations  # noqa: F401
from .assistant import answer  # noqa: F401
