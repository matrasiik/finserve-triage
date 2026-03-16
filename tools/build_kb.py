"""
FinServe — buduje vector store (ChromaDB) z KB i szablonów odpowiedzi.
Uruchom raz (lub po każdej zmianie w data/):
    py tools/build_kb.py
"""

import json
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

ROOT = Path(__file__).parent.parent
KB_PATH = ROOT / "data" / "knowledge_base.json"
TEMPLATES_PATH = ROOT / "data" / "response_templates.json"
CHROMA_DIR = ROOT / ".tmp" / "chroma"

EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


def get_collection(name: str, client: chromadb.PersistentClient):
    ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
    return client.get_or_create_collection(name=name, embedding_function=ef)


def build():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))

    # --- Knowledge Base ---
    kb_col = client.get_or_create_collection(
        name="knowledge_base",
        embedding_function=SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
    )
    kb_col.delete(where={"source": "kb"})  # reset przed przebudową

    with open(KB_PATH, encoding="utf-8") as f:
        kb = json.load(f)

    kb_docs, kb_ids, kb_metas = [], [], []
    for art in kb["articles"]:
        text = f"{art['title']}\n{art['content']}"
        kb_docs.append(text)
        kb_ids.append(art["id"])
        kb_metas.append({"source": "kb", "category": art["category"], "title": art["title"]})

    kb_col.upsert(documents=kb_docs, ids=kb_ids, metadatas=kb_metas)
    print(f"  KB: zaindeksowano {len(kb_docs)} artykułów")

    # --- Response Templates ---
    tpl_col = client.get_or_create_collection(
        name="response_templates",
        embedding_function=SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
    )
    tpl_col.delete(where={"source": "template"})

    with open(TEMPLATES_PATH, encoding="utf-8") as f:
        tpl = json.load(f)

    tpl_docs, tpl_ids, tpl_metas = [], [], []
    for t in tpl["templates"]:
        text = f"{t['scenario']}\nKategoria: {t['category']}\n{t['template']}"
        tpl_docs.append(text)
        tpl_ids.append(t["id"])
        tpl_metas.append({
            "source": "template",
            "category": t["category"],
            "scenario": t["scenario"],
            "tone": t["tone"]
        })

    tpl_col.upsert(documents=tpl_docs, ids=tpl_ids, metadatas=tpl_metas)
    print(f"  Szablony: zaindeksowano {len(tpl_docs)} szablonów")
    print(f"\nVector store zapisany w: {CHROMA_DIR}")


if __name__ == "__main__":
    print("Buduję vector store...")
    build()
    print("Gotowe.")
