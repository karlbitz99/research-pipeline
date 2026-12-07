"""The text-file interfaces between stages. These are deliberately small and explicit."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

STAGES = ("01_scope", "02_discover", "03_read", "04_evidence", "05_draft", "06_verify")
SELECTIONS = 6
MAX_SELECTIONS = 20
# The report and dashboard draw a distinct mark for each of up to six follow-up questions.
MAX_FOLLOW_UPS = 6
# Scope plans three subquestions, and the reply budget a user sets is sized for that many.
BASE_QUESTIONS = 3
# Evidence picks quotes for each research question and Draft writes about each, so their replies
# grow with the questions. Scope writes the questions; Verify reviews the draft as a whole.
SCALED_STAGES = ("04_evidence", "05_draft")
# Each evidence record has a short plain-English title saying what its quote shows. It is the
# model's summary, approved at review, never a quotation: no exact-excerpt check applies to it.
TITLE_WORDS = 16
TITLE_CHARS = 120


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Limits(Record):
    search_requests: int = Field(default=5, ge=1, le=100)
    sources: int = Field(default=8, ge=1, le=50)
    target_sources: int = Field(default=3, ge=1, le=50)
    candidate_pool: int = Field(default=10, ge=1, le=200)
    fetch_requests: int = Field(default=8, ge=1, le=200)
    acquisition_rounds: int = Field(default=1, ge=0, le=1)
    retry_wait_seconds: int = Field(default=30, ge=0, le=30)
    model_requests: int = Field(default=16, ge=1, le=200)
    followup_rounds: int = Field(default=1, ge=0, le=1)
    # The budget for one model reply, sized for BASE_QUESTIONS research questions.
    max_output_tokens: int = Field(default=2000, ge=256, le=8000)
    # Evidence and Draft replies may grow with extra research questions up to this many tokens.
    output_token_ceiling: int = Field(default=8000, ge=256, le=16000)
    context_chars: int = Field(default=60000, ge=4000, le=200000)
    source_chars: int = Field(default=6000, ge=1000, le=16000)
    min_source_prose: int = Field(default=1200, ge=0, le=20000)
    download_bytes: int = Field(default=10_000_000, ge=1024, le=50_000_000)

    @model_validator(mode="after")
    def ceiling_covers_budget(self):
        if self.output_token_ceiling < self.max_output_tokens:
            raise ValueError("The output-token ceiling cannot be lower than the output tokens "
                             "per reply.")
        return self


def output_token_budget(limits: Limits, stage: str, questions: int) -> int:
    """The tokens one model reply may use at this stage.

    max_output_tokens covers BASE_QUESTIONS research questions. At Evidence and Draft each
    question beyond that adds the same share again (a third, with three), up to the ceiling.
    Fewer questions never lower the budget.
    """
    if stage not in SCALED_STAGES or questions <= BASE_QUESTIONS:
        return limits.max_output_tokens
    scaled = -(-limits.max_output_tokens * questions // BASE_QUESTIONS)  # Round up.
    return min(limits.output_token_ceiling, scaled)


class Settings(Record):
    model: str = "Qwen/Qwen3-32B"
    provider: str = "cerebras"
    temperature: float = 0.2
    limits: Limits = Field(default_factory=Limits)


class ResearchBrief(Record):
    question: str = Field(min_length=3, max_length=4000)
    audience: str = Field(default="A curious reader", min_length=1, max_length=1000)
    inputs: list[str] = Field(default_factory=list)


class ResearchPlan(Record):
    question: str
    subquestions: list[str] = Field(min_length=1, max_length=6)
    queries: list[str] = Field(min_length=1, max_length=3)
    selection_criteria: list[str]


class Source(Record):
    id: str = Field(pattern=r"^S[0-9a-f]{12}$")
    title: str
    kind: Literal["web", "local"]
    location: str
    snippet: str = ""
    status: Literal["discovered", "read", "partial", "failed", "unavailable",
                    "temporary_error", "unsupported", "duplicate"] = "discovered"
    retrieved_at: str | None = None
    content_sha256: str | None = None
    note: str = ""
    discovery_queries: list[str] = Field(default_factory=list)
    rank_reason: str = ""
    http_status: int | None = None
    failure_kind: str | None = None
    attempts: int = 0
    total_segments: int = 0
    selected_segments: int = 0
    text_sha256: str | None = None
    duplicate_of: str | None = None
    prose_chars: int = 0
    # "thin": too few full sentences. "off_topic": the saved text shares too few words with the
    # source's own title and search preview, as when a site serves its home page instead.
    quality: Literal["ok", "thin", "off_topic"] = "ok"
    # Distinctive words in the title and search preview, and how many the saved text contains.
    topic_words: int = 0
    topic_words_found: int = 0
    pinned_segments: list[str] = Field(default_factory=list)
    # Set by the reviewer at Discover. Read tries it, Evidence quotes it, and the Draft cites it.
    reviewer_pick: bool = False


class FollowUp(Record):
    """A question an Evidence review raised and the relay searched again for.

    Python numbers these when it returns to Discover. A source is "found for" a follow-up when
    that question is among its discovery_queries.
    """
    id: str = Field(pattern=r"^F[1-9][0-9]*$")
    question: str = Field(min_length=1)
    raised_in_round: int = Field(ge=0)


class SourceInventory(Record):
    sources: list[Source]
    queries: list[str]
    notes: list[str] = Field(default_factory=list)
    candidates: list[Source] = Field(default_factory=list)
    replacements: list[dict[str, str]] = Field(default_factory=list)
    follow_ups: list[FollowUp] = Field(default_factory=list, max_length=MAX_FOLLOW_UPS)


class FollowUps(Record):
    follow_ups: list[FollowUp]


class CoverageAssessment(Record):
    target_sources: int
    usable_sources: int
    distinct_origins: int
    attempted_sources: int
    fetch_requests_used: int
    fetch_request_limit: int
    candidate_count: int
    thin_sources: int = 0
    off_topic_sources: int = 0
    sufficient: bool
    synthetic: bool = False
    issues: list[str]
    decision: Literal["pending", "continue_limited", "find_more"] = "pending"
    reason: str = Field(default="", max_length=2000)
    assessment_signature: str = ""


class Segment(Record):
    id: str
    text: str


class Document(Record):
    source: Source
    segments: list[Segment]
    omitted_segments: int = 0


class Documents(Record):
    documents: list[Document]


class EvidenceItem(Record):
    id: str = Field(pattern=r"^E[1-9][0-9]*$")
    # From schema 9; Python checks it at approval. Older records have none and show the ID alone.
    title: str = ""
    claim: str = Field(min_length=1)
    source_id: str
    segment_id: str
    excerpt: str = Field(min_length=1, max_length=600)
    kind: Literal["supported", "inference", "conflict"] = "supported"
    explanation: str = ""
    # Follow-up question IDs (F1, F2…) this quote helps answer. Python checks they exist.
    answers: list[str] = Field(default_factory=list, max_length=MAX_FOLLOW_UPS)


class ReleasedPick(Record):
    """A reviewer pick the Draft need not cite, because nothing in its saved text is usable.

    The model can propose one at Evidence; approving the Evidence review accepts it. A reviewer
    adds one by hand with the default `by`.
    """
    source_id: str
    reason: str = Field(min_length=1, max_length=1000)
    by: Literal["model", "reviewer"] = "reviewer"


class EvidenceSet(Record):
    items: list[EvidenceItem]
    gaps: list[str]
    followup_queries: list[str] = Field(default_factory=list, max_length=2)
    released_picks: list[ReleasedPick] = Field(default_factory=list)


class Draft(Record):
    markdown: str = Field(min_length=1)


class Passage(Record):
    id: str
    source_id: str
    segment_id: str
    start: int
    end: int
    text: str


class Passages(Record):
    passages: list[Passage]


class PassageGroup(Record):
    """What the model sees of one source: each passage is [passage_id, text], in reading order."""
    source_id: str
    title: str
    host: str
    reviewer_pick: bool = False
    quality: Literal["ok", "thin", "off_topic"] = "ok"
    found_for: list[str] = Field(default_factory=list)
    passages: list[tuple[str, str]]


class PassageGroups(Record):
    sources: list[PassageGroup]


class EvidenceSelection(Record):
    passage_id: str
    # What the passage shows, in the model's own words. Python checks it and stores it.
    title: str = Field(max_length=TITLE_CHARS)
    claim: str = Field(min_length=1, max_length=1200)
    kind: Literal["supported", "inference", "conflict"]
    explanation: str = Field(max_length=1600)
    answers: list[str] = Field(default_factory=list, max_length=MAX_FOLLOW_UPS)


class UnusablePick(Record):
    """A reviewer pick the task named, none of whose passages bears on the question."""
    source_id: str
    reason: str = Field(min_length=1, max_length=600)


class EvidenceSelections(Record):
    # Six, plus one for each source the reviewer picked; Python checks the exact number.
    new_items: list[EvidenceSelection] = Field(max_length=MAX_SELECTIONS)
    gaps: list[str]
    followup_queries: list[str] = Field(max_length=2)
    # Instead of quoting a pick that has nothing relevant. The reviewer sees and approves these.
    unusable_picks: list[UnusablePick] = Field(default_factory=list, max_length=MAX_SELECTIONS)


class CitedParagraph(Record):
    text: str = Field(min_length=1, max_length=5000)
    evidence_ids: list[str] = Field(min_length=1, max_length=12)


class SupportingParagraph(CitedParagraph):
    heading: str = Field(min_length=1, max_length=200)


class ReportComposition(Record):
    title: str = Field(min_length=1, max_length=300)
    main_claim: CitedParagraph
    supporting_paragraphs: list[SupportingParagraph] = Field(min_length=1, max_length=8)
    conclusion: CitedParagraph
    disagreements: list[CitedParagraph] = Field(max_length=6)
    limitations: list[str] = Field(max_length=20)


class Issue(Record):
    severity: Literal["error", "warning"]
    description: str
    evidence_ids: list[str] = Field(default_factory=list)


class SemanticReview(Record):
    summary: str
    issues: list[Issue]


class Audit(Record):
    mechanical_issues: list[str]
    semantic_review: SemanticReview
    citation_count: int
    evidence_count: int
    limitations: list[str]


class Usage(Record):
    model_requests: int = 0
    search_requests: int = 0
    fetch_requests: int = 0
    cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    external_requests: int = 0


class ReviewDecision(Record):
    generation: int
    round: int
    stage: str
    action: Literal["approve"] = "approve"
    approved_at: str
    before_hashes: dict[str, str]
    after_hashes: dict[str, str]
    snapshot: str
    inherited_from: str | None = None


class RunManifest(Record):
    schema_version: int = 1
    report_format: Literal["legacy-markdown", "structured-v1"] = "legacy-markdown"
    run_id: str
    started_at: str
    brief_sha256: str = ""
    implementation_sha256: str = ""
    mode: Literal["demo", "live", "replay"]
    fixture: str | None = None
    replay_source: str | None = None
    replay_generation: int | None = None
    replay_budget: dict[str, int] = Field(default_factory=dict)
    generation: int = 1
    entry_stage: str = STAGES[0]
    round: int = 0
    semantic_round: int = 0
    acquisition_round: int = 0
    derived_from: str | None = None
    status: Literal["running", "awaiting_review", "failed", "complete"] = "running"
    pending_stage: str | None = None
    error: str | None = None
    settings: Settings = Field(default_factory=Settings)
    usage: Usage = Field(default_factory=Usage)
    dependencies: dict[str, str]
    initial_hashes: dict[str, str] = Field(default_factory=dict)
    reviews: list[ReviewDecision] = Field(default_factory=list)
    live_integrations: dict[str, str] = Field(
        default_factory=lambda: {"hugging_face": "unverified", "serpapi": "unverified"}
    )
