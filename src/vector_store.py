import chromadb
from pathlib import Path


class VectorStore:
    def __init__(self, persist_dir: str = "data/chroma_db"):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.collection = self.client.get_or_create_collection(
            name="leads",
            metadata={"hnsw:space": "cosine"}
        )
        print(f"ChromaDB initialized at {self.persist_dir} ({self.collection.count()} documents)")

    def add(self, lead_id: str, text: str, metadata: dict = None):
        if not text or not text.strip():
            return
        meta = metadata or {}
        meta["lead_id"] = lead_id
        self.collection.upsert(
            ids=[lead_id],
            documents=[text],
            metadatas=[meta],
        )

    def add_batch(self, ids: list, texts: list, metadatas: list = None):
        valid = []
        for i, (doc_id, text) in enumerate(zip(ids, texts)):
            if text and text.strip():
                meta = (metadatas[i] if metadatas else {}) or {}
                meta["lead_id"] = doc_id
                valid.append((doc_id, text, meta))
        if not valid:
            return
        batch_ids, batch_docs, batch_metas = zip(*valid)
        self.collection.upsert(
            ids=list(batch_ids),
            documents=list(batch_docs),
            metadatas=list(batch_metas),
        )

    def search(self, query: str, top_k: int = 5) -> list:
        if self.collection.count() == 0:
            return []
        results = self.collection.query(
            query_texts=[query],
            n_results=min(top_k, self.collection.count()),
        )
        output = []
        if results and results["ids"]:
            for i, doc_id in enumerate(results["ids"][0]):
                output.append({
                    "lead_id": doc_id,
                    "score": 1.0 - results["distances"][0][i] if results.get("distances") else 0,
                    "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                })
        return output

    def remove(self, lead_id: str):
        try:
            self.collection.delete(ids=[lead_id])
        except Exception:
            pass

    def count(self) -> int:
        return self.collection.count()

    def get_existing_texts(self) -> dict:
        """Return {lead_id: document_text} for everything currently stored,
        so callers can diff against it instead of re-embedding unchanged docs."""
        if self.collection.count() == 0:
            return {}
        data = self.collection.get(include=["documents"])
        return dict(zip(data.get("ids", []), data.get("documents", [])))

    def rebuild(self, leads: list):
        self.client.delete_collection("leads")
        self.collection = self.client.get_or_create_collection(
            name="leads",
            metadata={"hnsw:space": "cosine"}
        )
        ids = []
        texts = []
        metadatas = []
        for lead in leads:
            lead_id = lead.get("id", "")
            text = lead.get("embedding_text", "")
            if lead_id and text and text.strip():
                l = lead.get("lead", {})
                cp = lead.get("company_profile", {})
                ids.append(lead_id)
                texts.append(text)
                metadatas.append({
                    "lead_id": lead_id,
                    "company": l.get("company", ""),
                    "industry": cp.get("industry", ""),
                    "name": l.get("name", ""),
                })
        if ids:
            self.collection.upsert(ids=ids, documents=texts, metadatas=metadatas)
        print(f"Vector store rebuilt with {len(ids)} documents.")
