"""Public-only downloads and deterministic, location-preserving text extraction."""

import base64
import http.client
import io
import ipaddress
import math
import re
import socket
import ssl
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import trafilatura
from pypdf import PdfReader

from .acquisition import SourceFetchError
from .models import Segment
from .storage import PipelineError, now


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise PipelineError("Sources must use a public HTTP(S) URL.")
    if parts.username or parts.password:
        raise PipelineError("URLs containing credentials are not supported.")
    try:
        port = parts.port
    except ValueError as exc:
        raise PipelineError("Invalid URL port.") from exc
    if port not in {None, 80, 443}:
        raise PipelineError("Only standard HTTP(S) ports are allowed.")
    host = parts.hostname.encode("idna").decode().lower()
    if ":" in host:
        host = f"[{host}]"
    authority = host + (f":{port}" if port else "")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}]
    return urlunsplit((parts.scheme.lower(), authority, parts.path or "/", urlencode(query), ""))


def public_addresses(host: str, port: int) -> list[str]:
    try:
        addresses = list(dict.fromkeys(
            entry[4][0] for entry in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        ))
    except OSError as exc:
        raise SourceFetchError("Source hostname could not be resolved.", retryable=True) from exc
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise PipelineError("Source resolves to a non-public network address.")
    return addresses


class PinnedHTTPConnection(http.client.HTTPConnection):
    """Connect to the validated address, eliminating a second DNS resolution."""

    def __init__(self, host: str, port: int, address: str, secure: bool):
        super().__init__(host, port, timeout=20)
        self.address = address
        self.secure = secure

    def connect(self) -> None:
        sock = socket.create_connection((self.address, self.port), timeout=self.timeout)
        try:
            self.sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=self.host
            ) if self.secure else sock
        except Exception:
            sock.close()
            raise


def fetch_public(url: str, max_bytes: int) -> dict:
    """No cookies, proxies, authentication, JS, or private-network redirects."""
    current = canonical_url(url)
    for _ in range(6):
        parts = urlsplit(current)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        addresses = public_addresses(parts.hostname or "", port)
        connection = PinnedHTTPConnection(
            parts.hostname or "", port, addresses[0], parts.scheme == "https"
        )
        try:
            target = urlunsplit(("", "", parts.path or "/", parts.query, ""))
            connection.request("GET", target, headers={
                "User-Agent": "ICMResearchPipeline/0.1 (educational research)",
                "Accept-Encoding": "identity",
                "Accept": "text/html,application/pdf,text/plain,text/markdown",
            })
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise PipelineError("Source returned a redirect without a destination.")
                current = canonical_url(urljoin(current, location))
                continue
            if response.status != 200:
                retry_after = None
                value = response.getheader("Retry-After")
                if value:
                    try:
                        retry_after = max(0, int(value))
                    except ValueError:
                        try:
                            date = parsedate_to_datetime(value)
                            if date.tzinfo is None:
                                date = date.replace(tzinfo=timezone.utc)
                            retry_after = max(0, (date - datetime.now(timezone.utc)).total_seconds())
                        except (TypeError, ValueError, OverflowError):
                            pass
                retryable = response.status in {408, 429, 500, 502, 503, 504}
                kind = "rate_limited" if response.status == 429 else (
                    "access_denied" if response.status in {401, 403} else "http_error"
                )
                raise SourceFetchError(f"Source returned HTTP {response.status}.",
                                       status=response.status, kind=kind, retryable=retryable,
                                       retry_after=retry_after)
            if response.getheader("Content-Encoding", "identity") != "identity":
                raise PipelineError("Source ignored the uncompressed download request.")
            content_type = response.getheader("Content-Type", "").split(";")[0].lower()
            if content_type not in {
                "text/html", "application/xhtml+xml", "application/pdf", "text/plain", "text/markdown"
            }:
                raise PipelineError(f"Unsupported source content type: {content_type or 'unknown'}.")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise PipelineError("Source exceeds the download size limit.")
            return {
                "url": current, "content_type": content_type,
                "body": base64.b64encode(body).decode(), "retrieved_at": now(),
            }
        except (OSError, http.client.HTTPException) as exc:
            raise SourceFetchError("Source download failed or timed out.", retryable=True) from exc
        finally:
            connection.close()
    raise PipelineError("Source exceeded the redirect limit.")


def paragraphs(text: str, prefix: str) -> list[Segment]:
    text = text.replace("\r\n", "\n").replace("\x00", "")
    blocks = [re.sub(r"\s+", " ", block).strip() for block in re.split(r"\n\s*\n", text)]
    chunks = []
    for block in filter(None, blocks):
        # Fixed-size chunks retain exact text; no model invents segment locations.
        chunks.extend(block[i:i + 1200] for i in range(0, len(block), 1200))
    return [Segment(id=f"{prefix}-b{i + 1}", text=chunk) for i, chunk in enumerate(chunks)]


def extract(body: bytes, content_type: str, filename: str = "") -> list[Segment]:
    if body.startswith(b"%PDF") or content_type == "application/pdf" or filename.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(body))
            if reader.is_encrypted:
                raise PipelineError("Encrypted PDFs are unsupported.")
            if len(reader.pages) > 500:
                raise PipelineError("PDF exceeds the 500-page extraction limit.")
            segments = []
            for number, page in enumerate(reader.pages, 1):
                segments.extend(paragraphs(page.extract_text() or "", f"p{number}"))
        except PipelineError:
            raise
        except Exception as exc:
            raise PipelineError("PDF could not be parsed.") from exc
    else:
        if "html" in content_type:
            text = trafilatura.extract(body, include_tables=True, include_comments=False) or ""
        else:
            text = body.decode("utf-8", errors="replace")
        segments = paragraphs(text, "p1")
    if not segments:
        raise PipelineError("No extractable text; the file may be empty or require OCR.")
    return segments


STOPWORDS = set(
    "the and for with what when how does are can that this from they their them was were has have "
    "had not but its into than then which who whom whose there these those such also may more most "
    "between about where while other some same only over under within".split()
)


def words(text: str) -> list[str]:
    return [word for word in re.findall(r"[^\W_]{3,}", text.lower()) if word not in STOPWORDS]


# A page is judged only with this many distinctive words to go on, and is off topic when its
# saved text contains fewer than a third of them. Live pages have matched 70% or more.
MIN_TOPIC_WORDS = 6
# Scripts written without spaces can't be split into words this way, so they aren't judged.
UNSPACED = re.compile(r"[฀-๿぀-ヿ一-鿿가-힣]")


def stem(word: str) -> str:
    """Fold a few English endings, so "causes" finds "cause" and "mortalities" "mortality"."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("ed") and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def topic_words(text: str, exclude: set[str] = frozenset()) -> set[str]:
    return {stem(word) for word in re.findall(r"[^\W\d_]{4,}", text.lower())
            if word not in STOPWORDS and word not in exclude}


def topic_match(title: str, snippet: str, location: str, text: str) -> tuple[int, int]:
    """How many distinctive words of a source's title and search preview its saved text has.

    A search result's title and preview come from the page the search engine saw. Saved text
    that shares few of their words is usually something else: the site's home page, a login
    wall, or a page that only links to the real document. Words in the host name are left out,
    since every page of a site carries them. Returns (found, total); total 0 means not judged.
    """
    if UNSPACED.search(title + snippet):
        return 0, 0
    host = set(re.findall(r"[^\W\d_]+", (urlsplit(location).hostname or "").lower()))
    wanted = topic_words(f"{title} {snippet}", host)
    return len(wanted & topic_words(text)), len(wanted)


def off_topic(found: int, total: int) -> bool:
    return total >= MIN_TOPIC_WORDS and found * 3 < total


def relevance(texts: list[str], question: str) -> list[float]:
    """BM25: a rare question word counts for more than one that appears in most passages."""
    counts = [Counter(words(text)) for text in texts]
    lengths = [sum(count.values()) for count in counts]
    average = sum(lengths) / len(lengths) if any(lengths) else 1
    weights = {}
    for word in dict.fromkeys(words(question)):
        found = sum(word in count for count in counts)
        weights[word] = math.log(1 + (len(texts) - found + 0.5) / (found + 0.5))
    # Rounding keeps ties, and so replays, independent of the machine's last float digit.
    return [round(sum(
        weight * count[word] * 2.2 / (count[word] + 1.2 * (0.25 + 0.75 * length / average))
        for word, weight in weights.items() if count[word]
    ), 6) for count, length in zip(counts, lengths)]


def select_text(sources: dict[str, list[Segment]], question: str, room: int, per_source: int,
                cost: Callable[[str, Segment], int], keep: dict[str, set[str]]) -> dict[str, list[Segment]]:
    """Share one prompt budget across sources, keeping each segment whole and in order.

    Kept segments and each source's best segment come first. Half the room, at most `per_source`
    each, is then split evenly, and the rest goes to the best remaining segments of any source.
    Word matching cannot find a passage that makes the point in different words.
    """
    entries = [(source, index, segment) for source, segments in sources.items()
               for index, segment in enumerate(segments)]
    if not entries:
        return {}
    sizes = {(source, index): cost(source, segment) for source, index, segment in entries}
    scores = relevance([segment.text for *_, segment in entries], question)
    # On ties earlier segments lead, so that no single source takes all the room.
    ranked = [entry for _, entry in sorted(zip(scores, entries), key=lambda pair: (-pair[0], pair[1][1]))]
    chosen = {(source, index) for source, index, segment in entries if segment.id in keep.get(source, set())}
    for source in sources:
        if not any(item[0] == source for item in chosen):
            chosen.add(next(entry[:2] for entry in ranked if entry[0] == source))
    spent = {source: sum(sizes[item] for item in chosen if item[0] == source) for source in sources}
    used = sum(spent.values())
    if used > room:
        raise PipelineError(
            f"The source text that must be included needs {used:,} characters, but the Evidence "
            f"prompt has room for {max(room, 0):,}. Pin fewer segments or use fewer sources."
        )
    share = min(per_source, room // (2 * len(sources)))
    for limited in (True, False):
        for source, index, _ in ranked:
            size = sizes[source, index]
            if (source, index) not in chosen and used + size <= room and (
                    not limited or spent[source] + size <= share):
                chosen.add((source, index))
                spent[source] += size
                used += size
    return {source: [segment for index, segment in enumerate(segments) if (source, index) in chosen]
            for source, segments in sources.items()}


def content_type_for(path: Path) -> str:
    return "application/pdf" if path.suffix.lower() == ".pdf" else "text/markdown"
