"""Deterministic candidate ranking, coverage checks, and bounded failure policy."""

import re
from difflib import SequenceMatcher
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

    return pair_copies(spread_hosts(sorted(candidates, key=score)))[:limit]


def spread_hosts(sources: list[Source]) -> list[Source]:
    first, rest, hosts = [], [], set()
    for source in sources:
        host = urlsplit(source.location).hostname or source.location
        (rest if host in hosts else first).append(source)
        hosts.add(host)
    return first + rest


def same_work(a: Source, b: Source) -> bool:
    """Likely the same text on another site: an identical snippet or near-identical title."""
    if {a.kind, b.kind} != {"web"} or urlsplit(a.location).hostname == urlsplit(b.location).hostname:
        return False  # One site can hold several sections under one title.
    left, right = ([" ".join(re.findall(r"[^\W_]+", text.lower())) for text in (s.title, s.snippet)]
                   for s in (a, b))
    if len(left[1]) >= 40 and left[1] == right[1]:
        return True
    if re.findall(r"\d+", left[0]) != re.findall(r"\d+", right[0]):
        return False  # "Part 1" and "Part 2" are different works.
    return (min(len(left[0]), len(right[0])) >= 20
            and SequenceMatcher(None, left[0], right[0], autojunk=False).ratio() >= 0.95)


def pair_copies(sources: list[Source], already_read: list[Source] = ()) -> list[Source]:
    """Keep a likely copy right behind its original, as the fallback if that download fails."""
    groups, redundant = [], []
    for source in sources:
        read = next((item for item in already_read if same_work(source, item)), None)
        group = next((items for items in groups if same_work(source, items[0])), None)
        if read or group:
            original = read or group[0]
            source.rank_reason = f"Possible copy of {original.id}. {source.rank_reason}"
        if read:
            redundant.append(source)
        elif group:
            group.append(source)
        else:
            groups.append([source])
    return [source for group in groups for source in group] + redundant


def select_initial(candidates: list[Source], target: int) -> tuple[list[Source], list[Source]]:
    """Split a ranked pool into selected sources and reserves; a copy is never selected."""
    selected, reserves = [], []
    for source in candidates:
        copy = any(same_work(source, item) for item in selected)
        (reserves if copy or len(selected) >= target else selected).append(source)
    return selected, reserves


def rank_followup(found: list[Source], reserves: list[Source], queries: list[str],
                  processed: list[Source], limit: int) -> list[Source]:
    """New finds lead, each judged by the query that found it, then reserves in reviewed order.

    Ranking a follow-up by the original question buries it: that question is already covered.
    """
    stopwords = {"what", "have", "does", "with", "from", "that", "when", "they", "their",
                 "this", "into", "about"}
    queues = []
    for query in queries:
        terms = set(re.findall(r"[a-z]{4,}", query.lower())) - stopwords
        scored = []
        for source in found:
            if source.discovery_queries[:1] == [query]:
                text = set(re.findall(r"[a-z]{4,}", (source.title + " " + source.snippet).lower()))
                source.rank_reason = (f"New follow-up find; matches {len(terms & text)} of {len(terms)} "
                                      "query words; review quality manually.")
                scored.append((-len(terms & text), source))
        queues.append([source for _, source in sorted(scored, key=lambda pair: pair[0])])
    fresh = []
    while any(queues):
        fresh += [queue.pop(0) for queue in queues if queue]
    read = [source for source in processed if source.status in {"read", "partial"}]
    ordered = pair_copies(spread_hosts(fresh), read) + reserves
    refused = {urlsplit(source.location).hostname for source in processed
               if source.failure_kind == "access_denied"}
    allowed = [s for s in ordered if urlsplit(s.location).hostname not in refused]
    return (allowed + [s for s in ordered if s not in allowed])[:limit]


def prose_chars(text: str) -> int:
    """Characters in full sentences. Menus, banners, and reference lists contribute little.

    This judges form only. It says nothing about relevance or accuracy.
    """
    total = 0
    for sentence in re.split(r"(?<=[.!?।؟])[\"'”’)\]]*\s+|(?<=[。！？])", text):
        sentence = sentence.strip()
        if not re.search(r"[.!?।؟。！？…][\"'”’)\]]*$", sentence):
            continue
        # Chinese, Japanese, and Korean sentences carry few or no spaces.
        dense = re.search(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7a3]", sentence)
        if len(sentence.split()) >= 8 or dense and len(sentence) >= 12:
            total += len(sentence)
    return total


def assess_coverage(inventory, documents: Documents, limits, target: int, fetch_used: int,
                    previous: CoverageAssessment | None = None, synthetic=False) -> CoverageAssessment:
    readable = [document.source for document in documents.documents if document.segments]
    sources = [source for source in readable if source.quality == "ok"]
    thin = [source for source in readable if source.quality == "thin"]
    unrelated = [source for source in readable if source.quality == "off_topic"]
    origins = {urlsplit(source.location).hostname if source.kind == "web" else source.location
               for source in sources}
    issues = []
    if len(sources) < target:
        issues.append(f"Only {len(sources)} usable sources are available; the target is {target}.")
    if len(origins) < min(2, target) and not synthetic:
        issues.append("Usable sources do not meet the baseline of two distinct source origins.")
    for source in thin:
        issues.append(f"{source.title} ({source.id}) has only {source.prose_chars:,} characters of full "
                      "sentences, so it does not count. It may be a banner, login page, or catalogue entry.")
    for source in unrelated:
        label = "Reviewer pick " if source.reviewer_pick else ""
        consequence = ("so it does not count and Evidence need not quote it" if source.reviewer_pick
                       else "so it does not count")
        issues.append(f"{label}{source.title} ({source.id}) has saved text that contains only "
                      f"{source.topic_words_found} of {source.topic_words} words from its title and "
                      f"search preview, {consequence}. It may be the site's home page or a page "
                      "that links to the real document, such as a PDF.")
    used = {source.id for source in readable}
    for source in [*inventory.sources, *inventory.candidates]:
        if source.reviewer_pick and source.id not in used:
            reason = source.note or ("It was not downloaded before the download budget ran out."
                                     if source.status == "discovered" else source.status)
            issues.append(f"Reviewer pick {source.title} ({source.id}) cannot be used: {reason}")
    if not readable:
        issues.append("No usable source text exists. Evidence generation is blocked.")
    if synthetic:
        issues.append("Scripted fixture: origin diversity and real research quality are not evaluated.")
    if fetch_used >= limits.fetch_requests:
        issues.append("The download-attempt budget is exhausted; no additional download will be made.")
    signature = digest(canonical({"target": target, "catalog": [
        [source.id, source.status, source.location] for source in inventory.sources
    ], "usable": [
        [doc.source.id, doc.source.text_sha256, doc.source.quality,
         [segment.model_dump() for segment in doc.segments]]
        for doc in documents.documents
    ]}))
    assessment = CoverageAssessment(
        target_sources=target, usable_sources=len(sources), distinct_origins=len(origins),
        attempted_sources=len(inventory.sources), fetch_requests_used=fetch_used,
        fetch_request_limit=limits.fetch_requests, candidate_count=len(inventory.candidates),
        thin_sources=len(thin), off_topic_sources=len(unrelated),
        sufficient=len(sources) >= target and (synthetic or len(origins) >= min(2, target)),
        synthetic=synthetic, issues=issues,
        assessment_signature=signature,
    )
    if previous and previous.assessment_signature == signature:
        assessment.decision, assessment.reason = previous.decision, previous.reason
    return assessment
