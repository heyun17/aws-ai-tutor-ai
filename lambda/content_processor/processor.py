"""Shared, deterministic RAG ingestion primitives; no AWS SDK dependency."""
import hashlib
import json
import math
import re
from uuid import UUID
from dataclasses import dataclass

MODEL = "global.cohere.embed-v4:0"
DIMENSIONS = 1024
REGION = "ap-northeast-2"
MAX_BYTES = 2_000_000
MAX_SECTIONS = 100
MAX_CHUNKS = 512
MAX_CHUNK_CHARS = 24_000
KEY = re.compile(r"raw/([0-9a-f-]{36})/([0-9a-f]{64})\.json\Z")

class Rejected(ValueError):
    """Permanent invalid or stale input; never include private content."""

@dataclass(frozen=True)
class Section:
    code: str
    title: str
    body_markdown: str

@dataclass(frozen=True)
class Manifest:
    unit_id: UUID
    sections: tuple[Section, ...]

def parse_key(key):
    m = KEY.fullmatch(key)
    if not m:
        raise Rejected("invalid_source_key")
    try:
        uid = UUID(m[1])
    except ValueError:
        raise Rejected("invalid_unit_id") from None
    if str(uid) != m[1]:
        raise Rejected("invalid_unit_id")
    return uid, m[2]

def split(body):
    # Same heading-based split and short-block merge as 12/20 benchmark.
    blocks = [x.strip() for x in re.split(r"(?m)(?=^#{1,6}\s+)", body) if x.strip()]
    merged = []
    for b in blocks:
        if merged and len(b) < 120:
            merged[-1] += "\n\n" + b
        else:
            merged.append(b)
    if len(merged) > 1 and len(merged[0]) < 120:
        merged[1] = merged[0] + "\n\n" + merged[1]
        merged.pop(0)
    return merged

def parse_manifest(raw, key):
    uid, digest = parse_key(key)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise Rejected("size_or_digest_mismatch")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise Rejected("invalid_json") from None
    if not isinstance(obj, dict) or set(obj) != {"schema_version", "unit_id", "sections"} or type(obj["schema_version"]) is not int or obj["schema_version"] != 1 or obj["unit_id"] != str(uid):
        raise Rejected("invalid_manifest")
    rows = obj["sections"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_SECTIONS:
        raise Rejected("invalid_sections")
    sections = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"code", "title", "body_markdown"}:
            raise Rejected("invalid_section")
        if not all(isinstance(row[k], str) and row[k].strip() and "\x00" not in row[k] for k in row):
            raise Rejected("invalid_section")
        if len(row["code"]) > 200 or len(row["title"]) > 300 or len(row["body_markdown"]) > 100000:
            raise Rejected("section_too_large")
        sections.append(Section(**row))
    if len({s.code for s in sections}) != len(sections):
        raise Rejected("duplicate_sections")
    return Manifest(uid, tuple(sections))

def chunks(manifest):
    rows = [(s.code, s.title + "\n" + part) for s in manifest.sections for part in split(s.body_markdown)]
    if not rows or len(rows) > MAX_CHUNKS or any(len(body) > MAX_CHUNK_CHARS for _, body in rows):
        raise Rejected("chunk_limit_exceeded")
    return rows

def vector(value):
    if not isinstance(value, list) or len(value) != DIMENSIONS or any(type(x) not in (float, int) or not math.isfinite(x) for x in value):
        raise ValueError("invalid_embedding")
    norm = math.sqrt(sum(x*x for x in value))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError("invalid_embedding")
    return [x/norm for x in value]

def embedding_request(text):
    return {"texts": [text], "input_type": "search_document", "embedding_types": ["float"],
            "output_dimension": DIMENSIONS, "truncate": "NONE"}

def encode_manifest(unit_id, sections):
    """Canonical UTF-8 snapshot; administrator writes to S3 after DB commit."""
    raw = json.dumps({"schema_version": 1, "unit_id": str(unit_id),
        "sections": [dict(code=s.code,title=s.title,body_markdown=s.body_markdown) for s in sections]},
        ensure_ascii=False, separators=(",",":")).encode("utf-8")
    key = f"raw/{unit_id}/{hashlib.sha256(raw).hexdigest()}.json"
    parse_manifest(raw,key)
    return key,raw
