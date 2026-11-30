"""Mechanical provenance checks are useful, but cannot establish semantic truth."""

import re

from .models import Documents, EvidenceSet

CITATION = re.compile(r"\[(E[1-9][0-9]*)\]")


def evidence_issues(evidence: EvidenceSet, documents: Documents) -> list[str]:
    issues, seen = [], set()
    sources = {doc.source.id: {s.id: s.text for s in doc.segments} for doc in documents.documents}
    for item in evidence.items:
        if item.id in seen:
            issues.append(f"Duplicate evidence ID: {item.id}")
        seen.add(item.id)
        if item.source_id not in sources:
            issues.append(f"{item.id}: missing source {item.source_id}")
            continue
        segment = sources[item.source_id].get(item.segment_id)
        if segment is None:
            issues.append(f"{item.id}: missing segment {item.segment_id}")
        elif item.excerpt not in segment:
            issues.append(f"{item.id}: excerpt does not match its source segment")
    return issues


def citation_issues(draft: str, evidence: EvidenceSet, documents: Documents) -> list[str]:
    issues = evidence_issues(evidence, documents)
    ids = {item.id for item in evidence.items}
    citations = CITATION.findall(draft)
    for missing in sorted(set(citations) - ids):
        issues.append(f"Draft cites unknown evidence: {missing}")
    if evidence.items and not citations:
        issues.append("Draft has evidence available but contains no evidence citations")
    in_findings = False
    for line in draft.splitlines():
        if line.startswith("## "):
            in_findings = line.lower().strip() in {"## findings", "## supported findings"}
        elif in_findings and line.startswith("- ") and not CITATION.search(line):
            issues.append("A finding bullet has no evidence citation")
    return list(dict.fromkeys(issues))
