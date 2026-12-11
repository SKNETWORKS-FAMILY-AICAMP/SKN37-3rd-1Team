"""Content-based identity shared by vector and BM25 indexes (no API calls)."""
import hashlib
from pathlib import Path

from models import EMBEDDING_MODEL, EMBEDDING_DIMENSIONS
from rag import loader, splitter


def corpus_fingerprint() -> str:
    digest = hashlib.sha256()
    digest.update(f'{EMBEDDING_MODEL}:{EMBEDDING_DIMENSIONS}:cosine'.encode())
    digest.update(f'{splitter.CHUNK_SIZE}:{splitter.CHUNK_OVERLAP}'.encode())
    for module in (loader, splitter):
        digest.update(Path(module.__file__).read_bytes())
    for path in (loader.RECIPE_PATH, loader.AIHUB_PATH, loader.MENU800_PATH):
        digest.update(str(path.resolve()).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
