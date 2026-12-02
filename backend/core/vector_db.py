import os
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct

class VectorDBService:
    def __init__(self):
        self.host = os.environ.get("QDRANT_HOST", "localhost")
        self.port = int(os.environ.get("QDRANT_PORT", "6333"))
        self.collection_name = "code_chunks"
        self.client = None
        self.connect()

    def connect(self):
        try:
            # For MVP, use memory or local disk if Qdrant isn't running, but prefer server.
            # Here we connect to the server. If it fails, fallback to memory for robustness, 
            # but ideally the user spins up a Qdrant instance.
            self.client = QdrantClient(host=self.host, port=self.port, timeout=1.0, check_compatibility=False)
            
            # Ensure collection exists
            collections = self.client.get_collections().collections
            if not any(c.name == self.collection_name for c in collections):
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=768, distance=Distance.COSINE) # 768 for CodeBERT
                )
            print("Connected to Qdrant successfully.")
        except Exception as e:
            print(f"Failed to connect to Qdrant server: {e}. Falling back to local storage.")
            qdrant_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/qdrant_local"))
            os.makedirs(qdrant_path, exist_ok=True)
            self.client = QdrantClient(path=qdrant_path)
            collections = self.client.get_collections().collections
            if not any(c.name == self.collection_name for c in collections):
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=768, distance=Distance.COSINE)
                )

    def store_chunk(self, repo_id: str, file_path: str, chunk_text: str, metadata: dict, embedding: list):
        if not self.client: return
        import uuid
        
        # Generate a deterministic UUID based on repo, file, and line/symbol to prevent duplicates
        unique_string = f"{repo_id}::{file_path}::{metadata.get('symbol', 'global')}::{metadata.get('line_start', 0)}"
        point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, unique_string))
        
        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload={"repo_id": repo_id, "file_path": file_path, "text": chunk_text, **metadata}
                )
            ]
        )

    def search(self, repo_id: str, query_embedding: list, limit: int = 5):
        if not self.client: return []
        from qdrant_client.http.models import Filter, FieldCondition, MatchValue
        
        try:
            results = self.client.query_points(
                collection_name=self.collection_name,
                query=query_embedding,
                query_filter=Filter(
                    must=[
                        FieldCondition(key="repo_id", match=MatchValue(value=repo_id))
                    ]
                ),
                limit=limit
            ).points
            return results
        except Exception as e:
            print(f"Qdrant search error: {e}")
            return []

vector_db = VectorDBService()
