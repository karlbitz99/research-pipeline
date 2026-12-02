"""Deterministic candidate ranking, coverage checks, and bounded failure policy."""

import re
from urllib.parse import urlsplit

from .models import CoverageAssessment, Documents, Source
from .storage import PipelineError, canonical, digest


class FetchBudgetExceeded(PipelineError):
    pass


class SourceFetchError(PipelineError):
    def __init__(self, message, *, status=None, kind="temporary", retryable=False, retry_after=None):
        super().__init__(message)
        self.status, self.kind = status, kind
        self.retryable, self.retry_after = retryable, retry_after


def classify_failure(exc: Exception) -> tuple[str, str, int | None]:
    if isinstance(exc, SourceFetchError):
        status = "temporary_error" if exc.retryable else "unavailable"
        return status, exc.kind, exc.status
    text = str(exc)
    match = re.search(r"HTTP (\d{3})", text)
    if match:
        code = int(match[1])
        return ("temporary_error", "temporary", code) if code in {408, 429, 500, 502, 503, 504} else (
            "unavailable", "access_denied" if code in {401, 403} else "http_error", code
        )
    if any(word in text.lower() for word in ("unsupported", "ocr", "encrypted", "no extractable", "pdf could")):
        return "unsupported", "extraction", None
    if any(word in text.lower() for word in ("non-public", "credentials", "escapes")):
        return "unavailable", "unsafe_location", None
    return "failed", "extraction_or_download", None


def rank_candidates(candidates: list[Source], question: str, limit: int) -> list[Source]:
    """A visible heuristic, not a claim that a domain guarantees source quality."""
    terms = set(re.findall(r"[a-z]{4,}", question.lower())) - {
        "what", "have", "does", "provided", "humanity", "city", "with", "from", "that",
    }

    def score(source):
        host = urlsplit(source.location).hostname or ""
        matches = len(terms & set(re.findall(r"[a-z]{4,}", (source.title + " " + source.snippet).lower())))
        official = host.endswith((".edu", ".gov"))
        source.rank_reason = f"Lexical relevance {matches}; " + (
            "education/government domain heuristic; review quality manually."
            if official else "search order used for ties; review quality manually."
        )
        return -(matches * 3 + int(official) * 2)

    ranked = sorted(candidates, key=score)
    first, rest, hosts = [], [], set()
    for source in ranked:
        host = urlsplit(source.location).hostname or source.location
        (rest if host in hosts else first).append(source)
        hosts.add(host)
    return (first + rest)[:limit]


def assess_coverage(inventory, documents: Documents, limits, target: int, fetch_used: int,
                    previous: CoverageAssessment | None = None, synthetic=False) -> CoverageAssessment:
    sources = [document.source for document in documents.documents if document.segments]
    origins = {urlsplit(source.location).hostname if source.kind == "web" else source.location
               for source in sources}
    issues = []
    if len(sources) < target:
        issues.append(f"Only {len(sources)} usable sources are available; the target is {target}.")
    if len(origins) < min(2, target) and not synthetic:
        issues.append("Usable sources do not meet the baseline of two distinct source origins.")
    if not sources:
        issues.append("No usable source text exists. Evidence generation is blocked.")
    if synthetic:
        issues.append("Scripted fixture: origin diversity and real research quality are not evaluated.")
    if fetch_used >= limits.fetch_requests:
        issues.append("The download-attempt budget is exhausted; no additional download will be made.")
    signature = digest(canonical({"target": target, "catalog": [
        [source.id, source.status, source.location] for source in inventory.sources
    ], "usable": [
        [doc.source.id, doc.source.text_sha256, [segment.model_dump() for segment in doc.segments]]
        for doc in documents.documents
    ]}))
    assessment = CoverageAssessment(
        target_sources=target, usable_sources=len(sources), distinct_origins=len(origins),
        attempted_sources=len(inventory.sources), fetch_requests_used=fetch_used,
        fetch_request_limit=limits.fetch_requests, candidate_count=len(inventory.candidates),
        sufficient=len(sources) >= target and (synthetic or len(origins) >= min(2, target)),
        synthetic=synthetic, issues=issues,
        assessment_signature=signature,
    )
    if previous and previous.assessment_signature == signature:
        assessment.decision, assessment.reason = previous.decision, previous.reason
    return assessment
