"""Small, local retrieval lab. Documents are data, not tool instructions."""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import PurePath

from business_assistant.security.policy import redact
from business_assistant.tools.file_reader import read_csv

MAX_BYTES = 256 * 1024
MAX_CHUNKS = 256


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    text: str
    offset: int


def load_document(name: str, data: bytes) -> list[Chunk]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("빈 파일 또는 256 KiB 크기 제한 초과")
    if "/" in name or "\\" in name or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise ValueError("잘못된 파일명")
    if redact(name) != name:
        raise ValueError("파일명에 민감 정보 패턴")
    suffix = PurePath(name).suffix.lower()
    if suffix not in {".txt", ".md", ".csv"}:
        raise ValueError("TXT, MD, CSV만 지원")
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("UTF-8 인코딩만 지원") from None
    if any(ord(c) < 32 and c not in "\n\r\t" for c in raw):
        raise ValueError("이진 또는 제어문자 포함")
    if redact(raw) != raw:
        raise ValueError("비밀키 패턴 감지: 합성 자료로 교체하세요")
    if suffix == ".csv":
        if not read_csv(data):
            raise ValueError("CSV 데이터가 비어 있음")
    normalized = unicodedata.normalize("NFKC", raw).replace("\r\n", "\n")
    if redact(normalized) != normalized:
        raise ValueError("비밀키 패턴 감지")
    if not normalized.strip():
        raise ValueError("내용 없음")
    rev = hashlib.sha256(name.encode() + b"\0" + data).hexdigest()
    # Overlap preserves nearby context and stable source offsets.
    chunks = [
        Chunk(f"{rev[:20]}-{pos}", name, normalized[pos : 900 + pos], pos)
        for pos in range(0, len(normalized), 750)
        if normalized[pos : 900 + pos].strip()
    ]
    if len(chunks) > MAX_CHUNKS:
        raise ValueError("문서 청크 수 제한 초과")
    return chunks


def features(text):
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    # Word + Korean-compatible character bigrams; not neural embeddings.
    return Counter([f"w:{w}" for w in words] + [f"g:{w[i : i + 2]}" for w in words for i in range(len(w) - 1)])


def search(chunks, query, allowed_ids, *, limit=5):
    if not isinstance(query, str) or not query.strip() or len(query) > 400 or not 1 <= limit <= 10:
        raise ValueError("검색어 또는 결과 제한 오류")
    if redact(query) != query:
        raise ValueError("비밀키 패턴 감지")
    scoped = [c for c in chunks if c.id in allowed_ids]
    if len(scoped) > MAX_CHUNKS:
        raise ValueError("검색 범위 초과")
    docs = [features(c.text) for c in scoped]
    df = Counter(k for d in docs for k in d)
    # TF-IDF sparse numeric vectors, cosine similarity, scope before scoring.
    q = features(query)

    def vector(counts):
        return {k: (1 + math.log(n)) * (1 + math.log((1 + len(docs)) / (1 + df[k]))) for k, n in counts.items()}

    qv = vector(q)
    qnorm = math.sqrt(sum(x * x for x in qv.values()))
    hits = []
    for c, d in zip(scoped, docs, strict=True):
        dv = vector(d)
        norm = math.sqrt(sum(x * x for x in dv.values()))
        if norm and qnorm:
            score = sum(v * dv.get(k, 0) for k, v in qv.items()) / (norm * qnorm)
            if score > 0:
                hits.append((c, min(1.0, score)))
    return sorted(hits, key=lambda h: (-h[1], h[0].id))[:limit]
