import torch

class SemanticIndexer:
    def __init__(self):
        self.model = None

    def _load_model(self):
        if self.model is None:
            # We lazy-load the model to save memory/startup time unless indexing is actually running
            print("Loading microsoft/codebert-base embedding model...")
            try:
                from sentence_transformers import SentenceTransformer
                # CodeBERT can be loaded in SentenceTransformer to get pooled embeddings.
                self.model = SentenceTransformer("microsoft/codebert-base")
            except Exception as e:
                print(f"Failed to load CodeBERT: {e}")
                self.model = None

    def generate_embedding(self, text: str) -> list:
        self._load_model()
        if not self.model or not text.strip():
            return [0.0] * 768
        
        # Max sequence length for codebert is 512 tokens
        embedding = self.model.encode(text[:2000], show_progress_bar=False)
        return embedding.tolist()

semantic_indexer = SemanticIndexer()
