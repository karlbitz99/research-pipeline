"""Code owns quotation copying, report layout, bibliography, and provenance.

These checks establish traceability, not semantic truth. The model interprets passages;
reviewers still decide whether a passage supports the associated claim.
"""

import re
from urllib.parse import quote, urlsplit

from .models import (
    SELECTIONS,
    Documents,
    EvidenceItem,
    EvidenceSelections,
    EvidenceSet,
    FollowUp,
    Passage,
    PassageGroup,
    PassageGroups,
    Passages,
    ReportComposition,
    Segment,
    Source,
    SourceInventory,
)
from .storage import canonical, digest
from .validation import CITATION, citation_issues

START = "<!-- report-provenance:start -->"
# One shape per follow-up question, in order, so a printed report keeps them apart without color.
FOLLOW_UP_MARKS = ("◆", "▲", "■", "●", "★", "⬢")
END = "<!-- report-provenance:end -->"
EMPTY_PARAGRAPHS = {
    "Main claim": "No supported answer could be established from the approved evidence set.",
    "Supporting analysis": "No evidence records were available for a cited supporting analysis.",
    "Conclusion": "The research question remains unanswered; additional readable, relevant evidence is required.",
}


def empty_report(question: str, evidence: EvidenceSet) -> str:
    lines = [f"# {plain(question)}", ""]
    for heading in ("Main claim", "Supporting analysis", "Disagreements",
                    "Limitations and open questions", "Conclusion"):
        text = EMPTY_PARAGRAPHS.get(heading)
        if heading == "Disagreements":
            text = "No conflicting findings were identified in this selected evidence set."
        if heading == "Limitations and open questions":
            text = "\n".join(f"- {plain(gap)}" for gap in evidence.gaps) or "No evidence was selected."
        lines += [f"## {heading}", "", text, ""]
    return "\n".join(lines)


def plain(text: str) -> str:
    """Model prose cannot supply Markdown structure, links, or citation syntax."""
    return re.sub(r"([\\`*_{}\[\]<>#!|])", r"\\\1", " ".join(text.split()))


def segment_passages(source_id: str, segment: Segment) -> list[Passage]:
    passages, start = [], 0
    while start < len(segment.text):
        end = min(start + 600, len(segment.text))
        if end < len(segment.text):
            boundaries = [m for m in re.finditer(r"[.!?]\s+|\s+", segment.text[start:end])
                          if m.start() > 0]
            preferred = [m for m in boundaries if m.start() >= 200 and
                         segment.text[start + m.start()] in ".!?"]
            candidates = preferred or boundaries
            if candidates:
                last = candidates[-1]
                end = start + last.start() + (1 if last in preferred else 0)
        raw = segment.text[start:end]
        leading = len(raw) - len(raw.lstrip())
        text = raw.strip()
        if text:
            offset = start + leading
            identity = [source_id, segment.id, offset, text]
            passages.append(Passage(
                id="P" + digest(canonical(identity))[:16], source_id=source_id,
                segment_id=segment.id, start=offset, end=offset + len(text), text=text,
            ))
        start = end
    return passages


def passages_for(documents: Documents) -> Passages:
    return Passages(passages=[
        passage for document in documents.documents for segment in document.segments
        for passage in segment_passages(document.source.id, segment)
    ])


def follow_up_mark(follow_up_id: str) -> str:
    return FOLLOW_UP_MARKS[(int(follow_up_id[1:]) - 1) % len(FOLLOW_UP_MARKS)]


def found_for(source: Source, follow_ups: list[FollowUp]) -> list[str]:
    """The follow-up questions whose search turned up this source."""
    return [item.id for item in follow_ups if item.question in source.discovery_queries]


def group_passages(documents: Documents, passages: Passages,
                   follow_ups: list[FollowUp] = ()) -> PassageGroups:
    """Name each source once and drop the offsets, which only Python needs."""
    groups = []
    for document in documents.documents:
        source = document.source
        items = [(p.id, p.text) for p in passages.passages if p.source_id == source.id]
        if items:
            host = urlsplit(source.location).hostname if source.kind == "web" else None
            groups.append(PassageGroup(source_id=source.id, title=source.title,
                                       host=host or "local document",
                                       reviewer_pick=source.reviewer_pick,
                                       found_for=found_for(source, follow_ups), passages=items))
    return PassageGroups(sources=groups)


def answer_issues(evidence: EvidenceSet, follow_ups: list[FollowUp]) -> list[str]:
    known = {item.id for item in follow_ups}
    return [f"{item.id} answers unknown follow-up question {fid}. Use one of: "
            f"{', '.join(sorted(known)) or 'none (no follow-up search has run)'}."
            for item in evidence.items for fid in item.answers if fid not in known]


def prompt_chars(source_id: str, segment: Segment) -> int:
    """Exactly what a segment adds to the grouped passages in the Evidence prompt."""
    return sum(len(canonical([p.id, p.text])) + 1 for p in segment_passages(source_id, segment))


def selection_issues(result: EvidenceSelections, passages: Passages,
                     required: list[str] = (), limit: int = SELECTIONS,
                     follow_ups: list[str] = ()) -> list[str]:
    by_id = {p.id: p for p in passages.passages}
    ids = [item.passage_id for item in result.new_items]
    issues = [f"Unknown passage ID: {pid}" for pid in ids if pid not in by_id]
    unknown = sorted({fid for item in result.new_items for fid in item.answers} - set(follow_ups))
    if unknown:
        issues.append(f"Unknown follow-up question in answers: {', '.join(unknown)}. "
                      + (f"Use only {', '.join(follow_ups)}, or []." if follow_ups
                         else "No follow-up question is open: leave answers empty."))
    if len(ids) != len(set(ids)):
        issues.append("Select each passage at most once.")
    if len(ids) > limit:
        issues.append(f"Select at most {limit} passages.")
    chosen = {by_id[pid].source_id for pid in ids if pid in by_id}
    missing = [source for source in required if source not in chosen]
    if missing:
        issues.append("The reviewer picked these sources; select at least one passage from each: "
                      + ", ".join(missing))
    return issues


def resolve_selections(result: EvidenceSelections, passages: Passages,
                       previous: EvidenceSet) -> EvidenceSet:
    by_id = {p.id: p for p in passages.passages}
    items = list(previous.items)
    next_id = max((int(item.id[1:]) for item in items), default=0) + 1
    for selected in result.new_items:
        passage = by_id[selected.passage_id]
        items.append(EvidenceItem(
            id=f"E{next_id}", claim=selected.claim, kind=selected.kind,
            explanation=selected.explanation, source_id=passage.source_id,
            segment_id=passage.segment_id, excerpt=passage.text,
            answers=list(dict.fromkeys(selected.answers)),
        ))
        next_id += 1
    return EvidenceSet(items=items, gaps=list(dict.fromkeys([*previous.gaps, *result.gaps])),
                       followup_queries=result.followup_queries)


def composition_issues(result: ReportComposition, evidence: EvidenceSet,
                       required: list[str] = (), follow_ups: list[str] = ()) -> list[str]:
    known = {item.id for item in evidence.items}
    issues = []
    paragraphs = [result.main_claim, *result.supporting_paragraphs,
                  *result.disagreements, result.conclusion]
    for paragraph in paragraphs:
        for eid in paragraph.evidence_ids:
            if eid not in known:
                issues.append(f"Unknown evidence ID: {eid}")
        if CITATION.search(paragraph.text) or re.search(r"\]\([^)]*\)", paragraph.text):
            issues.append("Return plain prose; put citations only in evidence_ids.")
    cited = {eid for paragraph in paragraphs for eid in paragraph.evidence_ids}
    for source in required:
        ids = [item.id for item in evidence.items if item.source_id == source]
        if not cited.intersection(ids):
            issues.append(f"The reviewer picked {source}; cite at least one of {', '.join(ids)}.")
    for fid in follow_ups:
        ids = [item.id for item in evidence.items if fid in item.answers]
        if ids and not cited.intersection(ids):
            issues.append(f"Follow-up question {fid} has approved answers; cite at least one of "
                          f"{', '.join(ids)}.")
    return list(dict.fromkeys(issues))


def compose(result: ReportComposition, evidence: EvidenceSet) -> str:
    def paragraph(item):
        citations = " ".join(f"[{eid}]" for eid in dict.fromkeys(item.evidence_ids))
        return f"{plain(item.text)} {citations}"

    lines = [f"# {plain(result.title)}", "", "## Main claim", "",
             paragraph(result.main_claim), "", "## Supporting analysis", ""]
    for item in result.supporting_paragraphs:
        lines += [f"### {plain(item.heading)}", "", paragraph(item), ""]
    lines += ["## Disagreements", ""]
    lines += ([paragraph(p) + "\n" for p in result.disagreements] if result.disagreements else
              ["No conflicting findings were identified in this selected evidence set.\n"])
    lines += ["## Limitations and open questions", ""]
    gaps = list(dict.fromkeys([*evidence.gaps, *result.limitations]))
    lines += [f"- {plain(gap)}" for gap in gaps] or ["No additional limitations were recorded."]
    lines += ["", "## Conclusion", "", paragraph(result.conclusion), ""]
    return "\n".join(lines)


def narrative(markdown: str) -> str:
    """Only this bounded region is generated; edited narrative remains authoritative."""
    if START in markdown:
        return markdown.split(START, 1)[0].rstrip() + "\n"
    return markdown.rstrip() + "\n"


def location_label(source, segment: str) -> str:
    pdf = source.location.lower().split("?", 1)[0].endswith(".pdf")
    page = re.match(r"p(\d+)-b\d+$", segment)
    return (f"PDF page {page[1]}; " if pdf and page else "") + f"normalized segment {segment}"


def report_claims(body: str, evidence: EvidenceSet) -> list[dict]:
    """Each cited paragraph, where it sits, and the follow-ups its evidence answers."""
    answers = {item.id: item.answers for item in evidence.items}
    claims, section, heading = [], "", ""
    for block in re.split(r"\n\s*\n", body):
        if block.startswith("## "):
            section, heading = block[3:].strip(), ""
            continue
        if block.startswith("### "):
            first, _, block = block.partition("\n")
            heading = first[4:].strip()
        if CITATION.search(block):
            cited = list(dict.fromkeys(CITATION.findall(block)))
            claims.append({"section": section, "heading": heading, "paragraph": block.strip(),
                           "evidence_ids": cited,
                           "follow_ups": list(dict.fromkeys(
                               fid for eid in cited for fid in answers.get(eid, [])))})
    return claims


def follow_up_trail(evidence: EvidenceSet, inventory: SourceInventory, cited: list[str],
                    claims: list[dict]) -> list[dict]:
    """Per follow-up question: the sources found for it, its answers, and where they're cited."""
    trail = []
    for item in inventory.follow_ups:
        found = [source for source in inventory.sources
                 if item.question in source.discovery_queries]
        answering = [record.id for record in evidence.items if item.id in record.answers]
        places = list(dict.fromkeys(
            claim["section"] + (f" › {claim['heading']}" if claim["heading"] else "")
            for claim in claims if item.id in claim["follow_ups"]))
        trail.append(item.model_dump() | {
            "mark": follow_up_mark(item.id),
            "sources": [source.id for source in found],
            "read_sources": [source.id for source in found if source.status in {"read", "partial"}],
            "evidence_ids": answering,
            "cited_evidence_ids": [eid for eid in answering if eid in cited],
            "places": places,
        })
    return trail


def provenance(markdown: str, evidence: EvidenceSet, inventory: SourceInventory,
               prefix: str = "") -> tuple[str, dict]:
    body = narrative(markdown)
    ids = list(dict.fromkeys(CITATION.findall(body)))
    by_id = {item.id: item for item in evidence.items}
    sources = {source.id: source for source in inventory.sources}
    follow_ups = inventory.follow_ups
    known = {item.id for item in follow_ups}

    def marks(fids: list[str]) -> str:
        return ", ".join(f"{follow_up_mark(fid)} {fid}" for fid in fids if fid in known)

    used = [by_id[eid] for eid in ids if eid in by_id]
    source_ids = list(dict.fromkeys(item.source_id for item in used))
    claims = report_claims(body, evidence)
    trail = follow_up_trail(evidence, inventory, ids, claims)
    lines = [START, ""]
    if trail:
        lines += ["## Follow-up questions", "",
                  "An Evidence review raised these questions, and the relay searched again "
                  "for them.", ""]
        for item in trail:
            text = f"- {item['mark']} **{item['id']}**: {plain(item['question'])} "
            text += (f"Sources found for it and read: {', '.join(item['read_sources'])}. "
                     if item["read_sources"] else "No source found for it could be read. ")
            if item["cited_evidence_ids"]:
                text += (f"Answered by {', '.join(item['cited_evidence_ids'])} in "
                         f"{'; '.join(item['places'])}.")
            elif item["evidence_ids"]:
                text += (f"Its approved answers ({', '.join(item['evidence_ids'])}) "
                         "are not cited here.")
            else:
                text += "No approved quote answers it, so it remains open."
            lines += [text, ""]
    lines += ["## References", ""]
    for sid in source_ids:
        source = sources[sid]
        original = (f"[{plain(source.title)}]({quote(source.location, safe='/:?=&%#@+;,')})"
                    if source.location.startswith(("http://", "https://")) else
                    f"{plain(source.title)} — `{source.location.replace('`', '')}`")
        searched = found_for(source, follow_ups)
        lines += [f"- **{sid}**. {original}. "
                  + (f"Found for follow-up {marks(searched)}. " if searched else "")
                  + f"Retrieved: {source.retrieved_at or 'not recorded'}. "
                  f"[Saved source text]({prefix}03_read/texts/{sid}.md).", ""]
    lines += ["## Evidence trail", "",
              "Citation checks verify identifiers and exact quotations. Semantic support remains "
              "subject to model and human review.", ""]
    records = []
    for item in used:
        source = sources[item.source_id]
        location = location_label(source, item.segment_id)
        lines += [f"### {item.id}", "", f"**{plain(item.kind)}**: {plain(item.claim)}", "",
                  f"Source: **{source.id}**, {location}. "
                  f"[Saved source text]({prefix}03_read/texts/{source.id}.md) · "
                  f"[Evidence record]({prefix}04_evidence/evidence.md#{item.id.lower()})", ""]
        if marks(item.answers):
            lines += [f"Answers follow-up {marks(item.answers)}.", ""]
        lines += [f"> {plain(item.excerpt)}", "", plain(item.explanation), ""]
        records.append({**item.model_dump(), "source": source.model_dump(),
                        "location_label": location, "found_for": found_for(source, follow_ups),
                        "source_path": f"03_read/texts/{source.id}.md"})
    lines += [END, ""]
    data = {"format": "structured-v1", "citations": ids, "evidence": records,
            "sources": [sources[sid].model_dump() for sid in source_ids],
            "narrative_sha256": digest(body),
            "scope": "Exact provenance is mechanically checked; semantic support requires review.",
            "claims": claims, "follow_ups": trail}
    return body + "\n" + "\n".join(lines), data


def report_issues(markdown: str, evidence: EvidenceSet, documents: Documents) -> list[str]:
    body = narrative(markdown)
    issues = citation_issues(body, evidence, documents)
    headings = re.findall(r"^## (.+)$", body, re.M)
    required = ["Main claim", "Supporting analysis", "Disagreements",
                "Limitations and open questions", "Conclusion"]
    for heading in required:
        if headings.count(heading) != 1:
            issues.append(f"Report requires exactly one '## {heading}' section.")
    if [h for h in headings if h in required] != required:
        issues.append("Report sections must follow the required order.")
    parts = re.split(r"^## (.+)\n", body, flags=re.M)
    for heading, content in zip(parts[1::2], parts[2::2]):
        if heading not in {"Main claim", "Supporting analysis", "Conclusion", "Disagreements"}:
            continue
        content = re.sub(r"^### [^\n]*$", "", content, flags=re.M)
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
        if not paragraphs:
            issues.append(f"Report section is empty: {heading}")
        for paragraph in paragraphs:
            if not evidence.items and paragraph == EMPTY_PARAGRAPHS.get(heading):
                continue
            if heading == "Disagreements" and paragraph == (
                "No conflicting findings were identified in this selected evidence set."):
                continue
            if not CITATION.search(paragraph):
                issues.append(f"Uncited paragraph in {heading}.")
    return list(dict.fromkeys(issues))
