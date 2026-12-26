"""Unified Hybrid RAG engine over BOTH:
  1. Version-controlled Markdown policy files (`knowledge/policies/*.md`)
  2. Dynamic UI-managed `KnowledgeDocument` rows created by staff in ResolveIQ

Features:
- Incremental SHA-256 content hashing (skips unchanged chunks on re-ingest)
- Live sync helpers (`sync_knowledge_document`, `remove_knowledge_document`)
- Thread-safe in-process numpy matrix cache with smoothed IDF weighting
- Sub-millisecond cosine similarity search at query time
"""
import hashlib
import threading
from pathlib import Path

import numpy as np
from django.conf import settings
from django.db.models import Count, Max

from .embeddings import get_embedder
from .models import PolicyChunk

_cache = {}
_cache_lock = threading.Lock()
EMBED_VERSION = "v4"


def invalidate_index():
    with _cache_lock:
        _cache.clear()


def parse_markdown_text(source, title, content, origin="file"):
    """Split markdown text by `## heading` sections; falls back to a single Overview chunk."""
    sections, current = [], None
    doc_title = title
    for line in (content or "").splitlines():
        if line.startswith("## "):
            current = {"heading": line[3:].strip()[:200], "lines": []}
            sections.append(current)
        elif line.startswith("# ") and origin == "file":
            doc_title = line[2:].strip()[:180]
        elif current is not None:
            current["lines"].append(line)

    chunks = []
    for section in sections:
        body = "\n".join(section["lines"]).strip()
        if body:
            chunks.append(
                {
                    "source": source,
                    "title": doc_title,
                    "heading": section["heading"],
                    "text": body,
                    "origin": origin,
                }
            )
    if not chunks and (content or "").strip():
        chunks.append(
            {
                "source": source,
                "title": doc_title,
                "heading": "Overview",
                "text": content.strip(),
                "origin": origin,
            }
        )
    return chunks


def parse_policy_file(path):
    path = Path(path)
    default_title = path.stem.replace("_", " ").title()
    return parse_markdown_text(
        source=path.stem,
        title=default_title,
        content=path.read_text(encoding="utf-8"),
        origin="file",
    )


def load_policy_chunks(policy_dir=None, include_db_docs=True):
    policy_dir = Path(policy_dir or settings.POLICY_DIR)
    chunks = []
    if policy_dir.exists():
        for path in sorted(policy_dir.glob("*.md")):
            chunks.extend(parse_policy_file(path))
    if include_db_docs:
        from support.models import KnowledgeDocument

        for doc in KnowledgeDocument.objects.all().order_by("id"):
            chunks.extend(
                parse_markdown_text(
                    source=f"kb_doc_{doc.id}",
                    title=doc.title,
                    content=doc.content,
                    origin="database",
                )
            )
    return chunks


def _embed_text(chunk):
    return f"{chunk['title']}. {chunk['heading']}. {chunk['heading']}. {chunk['heading']}. {chunk['text']}"


def _chunk_hash(embedder_name, chunk):
    payload = f"{EMBED_VERSION}|{embedder_name}|{chunk['title']}|{chunk['heading']}|{chunk['text']}"
    return hashlib.sha256(payload.encode()).hexdigest()


def _normalize(matrix):
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def ingest(policy_dir=None, include_db_docs=True):
    """Synchronize PolicyChunk rows with policy files and DB KnowledgeDocuments."""
    embedder = get_embedder()
    chunks = load_policy_chunks(policy_dir, include_db_docs=include_db_docs)
    existing = {(c.source, c.heading): c for c in PolicyChunk.objects.all()}
    stats = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0}

    todo, seen = [], set()
    for chunk in chunks:
        key = (chunk["source"], chunk["heading"])
        seen.add(key)
        row = existing.get(key)
        digest = _chunk_hash(embedder.name, chunk)
        if row is not None and row.content_hash == digest and row.embedder == embedder.name:
            stats["unchanged"] += 1
            continue
        chunk["content_hash"] = digest
        todo.append((chunk, row))

    if todo:
        vectors = embedder.embed([_embed_text(c) for c, _ in todo])
        for (chunk, row), vector in zip(todo, vectors):
            values = {
                "title": chunk["title"],
                "text": chunk["text"],
                "embedding": embedder.encode(vector),
                "embedder": embedder.name,
                "content_hash": chunk["content_hash"],
                "origin": chunk.get("origin", "file"),
            }
            if row is None:
                PolicyChunk.objects.create(source=chunk["source"], heading=chunk["heading"], **values)
                stats["added"] += 1
            else:
                for field, value in values.items():
                    setattr(row, field, value)
                row.save()
                stats["updated"] += 1

    stale = [row.pk for key, row in existing.items() if key not in seen]
    if stale:
        PolicyChunk.objects.filter(pk__in=stale).delete()
        stats["removed"] = len(stale)

    invalidate_index()
    return stats


def sync_knowledge_document(doc):
    """Incrementally embed & index a single UI-managed KnowledgeDocument immediately."""
    embedder = get_embedder()
    source = f"kb_doc_{doc.id}"
    chunks = parse_markdown_text(source=source, title=doc.title, content=doc.content, origin="database")
    PolicyChunk.objects.filter(source=source).delete()
    if chunks:
        vectors = embedder.embed([_embed_text(c) for c in chunks])
        PolicyChunk.objects.bulk_create(
            [
                PolicyChunk(
                    source=source,
                    title=c["title"],
                    heading=c["heading"],
                    text=c["text"],
                    embedding=embedder.encode(vec),
                    embedder=embedder.name,
                    content_hash=_chunk_hash(embedder.name, c),
                    origin="database",
                )
                for c, vec in zip(chunks, vectors)
            ]
        )
    invalidate_index()


def remove_knowledge_document(doc_id):
    PolicyChunk.objects.filter(source=f"kb_doc_{doc_id}").delete()
    invalidate_index()


def chunk_count():
    return PolicyChunk.objects.count()


def _load_index(embedder_name):
    rows = PolicyChunk.objects.filter(embedder=embedder_name)
    stamp = rows.aggregate(n=Count("id"), last_id=Max("id"), last_update=Max("updated_at"))
    key = (embedder_name, stamp["n"], stamp["last_id"], stamp["last_update"])
    with _cache_lock:
        cached = _cache.get("index")
        if cached and cached["key"] == key:
            return cached

    chunks = list(rows.order_by("id"))
    if not chunks:
        invalidate_index()
        return None

    embedder = get_embedder()
    matrix = np.stack([embedder.decode(c.embedding) for c in chunks]).astype(np.float32)
    idf = None
    if getattr(embedder, "uses_idf", False):
        doc_freq = (np.abs(matrix) > 0).sum(axis=0)
        idf = (np.log((len(chunks) + 1) / (doc_freq + 1)) + 1.0).astype(np.float32)
        matrix = _normalize(matrix * idf)

    index = {
        "key": key,
        "matrix": matrix,
        "idf": idf,
        "meta": [
            {"source": c.title, "heading": c.heading, "text": c.text, "origin": c.origin}
            for c in chunks
        ],
    }
    with _cache_lock:
        _cache["index"] = index
    return index


def search(query, top_k=None, min_score=None):
    """Return top-k matching knowledge sections: [{source, heading, text, origin, score}]."""
    top_k = top_k or settings.RAG_TOP_K
    min_score = settings.RAG_MIN_SCORE if min_score is None else min_score
    query = (query or "").strip()[:500]
    if not query:
        return []
    embedder = get_embedder()
    index = _load_index(embedder.name)
    if index is None:
        return []
    query_vec = embedder.embed([query])[0]
    if index["idf"] is not None:
        query_vec = _normalize(query_vec * index["idf"])
    scores = index["matrix"] @ query_vec
    best = np.argsort(-scores)[:top_k]
    return [
        {**index["meta"][i], "score": round(float(scores[i]), 3)}
        for i in best
        if scores[i] >= min_score
    ]
