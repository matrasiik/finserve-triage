"""
FinServe — semantic search po KB i szablonach (RAG retrieval).
"""

import json
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

ROOT = Path(__file__).parent.parent
CHROMA_DIR = ROOT / ".tmp" / "chroma"
EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

_client = None
_ef = None


def _get_client():
    global _client, _ef
    if _client is None:
        if not CHROMA_DIR.exists():
            raise RuntimeError("Vector store nie istnieje. Uruchom najpierw: py tools/build_kb.py")
        _client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
    return _client, _ef


def search_kb(query: str, n_results: int = 3) -> list[dict]:
    """Zwraca top-n artykułów KB najbardziej pasujących do zapytania."""
    client, ef = _get_client()
    col = client.get_collection(name="knowledge_base", embedding_function=ef)
    results = col.query(query_texts=[query], n_results=n_results)

    articles = []
    for i, doc_id in enumerate(results["ids"][0]):
        meta = results["metadatas"][0][i]
        articles.append({
            "id": doc_id,
            "title": meta["title"],
            "category": meta["category"],
            "content": results["documents"][0][i],
            "score": round(1 - results["distances"][0][i], 3)
        })
    return articles


def search_templates(query: str, n_results: int = 2) -> list[dict]:
    """Zwraca top-n szablonów odpowiedzi najbardziej pasujących do zapytania."""
    client, ef = _get_client()
    col = client.get_collection(name="response_templates", embedding_function=ef)
    results = col.query(query_texts=[query], n_results=n_results)

    templates = []
    for i, doc_id in enumerate(results["ids"][0]):
        meta = results["metadatas"][0][i]
        # wyciągnij sam template (bez nagłówka scenariusza)
        full_doc = results["documents"][0][i]
        template_text = "\n".join(full_doc.split("\n")[2:])  # pomiń pierwsze 2 linie
        templates.append({
            "id": doc_id,
            "scenario": meta["scenario"],
            "category": meta["category"],
            "tone": meta["tone"],
            "template": template_text,
            "score": round(1 - results["distances"][0][i], 3)
        })
    return templates


if __name__ == "__main__":
    # szybki test
    query = "Nie mogę zalogować się do portalu, jutro mam spłatę"
    print(f"Query: {query}\n")
    print("=== KB Articles ===")
    for a in search_kb(query):
        print(f"  [{a['score']:.2f}] {a['id']}: {a['title']}")
    print("\n=== Templates ===")
    for t in search_templates(query):
        print(f"  [{t['score']:.2f}] {t['id']}: {t['scenario']}")
