"""Small transparent lexical RAG retrieval (TF-IDF cosine), Russian/English."""
from collections import Counter
import math
from pathlib import Path
import re

KB_DIR = Path(__file__).with_name("knowledge_base")

def tokens(text: str) -> list[str]:
    return [w[:5] if len(w) > 5 else w for w in re.findall(r"[\w]+", text.lower(), re.UNICODE) if len(w) > 2]

def load_documents() -> list[dict]:
    docs = []
    for path in sorted(KB_DIR.glob("KB-*.md")):
        text = path.read_text(encoding="utf-8").strip()
        title, _, body = text.partition("\n")
        docs.append({"id": path.stem, "title": title.lstrip("# ").strip(), "file": "knowledge_base/" + path.name, "excerpt": body.strip()})
    return docs

def retrieve(query: str, limit: int = 4) -> list[dict]:
    if not 1 <= limit <= 5:
        raise ValueError("limit must be 1..5")
    docs = load_documents()
    if not docs:
        return []
    counts = [Counter(tokens(d["title"] + " " + d["excerpt"])) for d in docs]
    query_counts = Counter(tokens(query))
    df = Counter(term for doc in counts for term in doc)
    def vector(count):
        return {term: (1 + math.log(tf)) * (math.log((1 + len(docs)) / (1 + df[term])) + 1)
                for term, tf in count.items() if term in df}
    q = vector(query_counts)
    qnorm = math.sqrt(sum(v*v for v in q.values()))
    ranked = []
    for doc, count in zip(docs, counts):
        v = vector(count)
        norm = math.sqrt(sum(x*x for x in v.values()))
        score = sum(q[t] * v.get(t, 0) for t in q) / (qnorm * norm) if qnorm and norm else 0
        if score > 0:
            ranked.append({**doc, "score": round(score, 4)})
    return sorted(ranked, key=lambda x: (-x["score"], x["id"]))[:limit]

