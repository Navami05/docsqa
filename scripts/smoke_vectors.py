from types import SimpleNamespace

from app.config import settings
from app.services import vectorstore

settings.chroma_dir = "data/chroma_smoke"

texts = [
    "Wind turbines convert the kinetic energy of wind into electricity.",
    "Pasta is cooked in boiling salted water until it is tender.",
    "Solar panels generate power from sunlight using photovoltaic cells.",
]
chunks = [
    SimpleNamespace(id=i + 1, user_id=1, document_id=1, chunk_index=i, page=None, content=t)
    for i, t in enumerate(texts)
]
vectorstore.add_chunks(chunks, "smoke.txt")

for who in (1, 2):
    print(f"\nUser {who} asks: how do turbines produce power?")
    for hit in vectorstore.search("how do turbines produce power?", user_id=who, k=3):
        print(f"  {hit['score']:.2f}  {hit['text']}")
    print("  (no results)" if not vectorstore.search("turbines", user_id=who) else "")