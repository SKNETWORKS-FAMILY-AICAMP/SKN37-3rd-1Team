from collections import Counter
"""Original Chroma collection/embedding identity; reconcile content and deletions."""
import json
import os
import threading
from functools import lru_cache
from pathlib import Path

from langchain_chroma import Chroma
from models import get_embeddings, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS
from rag.splitter import load_and_split_documents
from rag.corpus import corpus_fingerprint

BASE_DIR = Path(__file__).resolve().parents[1]
VECTORSTORE_DIR = Path((os.getenv('TABLEMATE_VECTORSTORE_DIR') or str(BASE_DIR / 'data/vectorstore/chroma'))).resolve()
COLLECTION_NAME = 'tablemate_food'
BATCH_SIZE = 100
_LOCK = threading.RLock()


class StaleIndexError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_vectorstore() -> Chroma:
    VECTORSTORE_DIR.mkdir(parents=True, exist_ok=True)
    store = Chroma(collection_name=COLLECTION_NAME, embedding_function=get_embeddings(),
                   persist_directory=str(VECTORSTORE_DIR), collection_metadata={'hnsw:space': 'cosine'})
    metadata = store._collection.metadata or {}
    if metadata.get('hnsw:space') != 'cosine':
        raise ValueError('Existing collection must use cosine; do not overwrite its metric.')
    return store


def _manifest_path():
    return VECTORSTORE_DIR / (COLLECTION_NAME + '.manifest.json')


def load_vectorstore() -> Chroma:
    with _LOCK:
        if not (VECTORSTORE_DIR / 'chroma.sqlite3').is_file():
            raise FileNotFoundError('Build index first: python -m rag.vectorstore')
        try:
            manifest = json.loads(_manifest_path().read_text())
        except (FileNotFoundError, ValueError):
            raise StaleIndexError('Unverified legacy index. Run python -m rag.vectorstore to reconcile.') from None
        if manifest.get('fingerprint') != corpus_fingerprint():
            raise StaleIndexError('Data changed. Run python -m rag.vectorstore before retrieval.')
        store = get_vectorstore()
        if not store.get(include=[])['ids']:
            raise ValueError('Vector DB contains no documents.')
        return store


def build_vectorstore(verbose: bool = True) -> Chroma:
    with _LOCK:
        fingerprint = corpus_fingerprint()
        chunks = load_and_split_documents(verbose=verbose)
        if fingerprint != corpus_fingerprint():
            raise StaleIndexError('Data changed during loading; retry indexing.')
        store = get_vectorstore()
        old = store.get(include=['documents', 'metadatas'])
        old_map = {i: (text, meta or {}) for i, text, meta in
                   zip(old['ids'], old['documents'], old['metadatas'])}
        expected = {d.metadata['chunk_id'] for d in chunks}
        pending = [d for d in chunks if old_map.get(d.metadata['chunk_id']) != (d.page_content, d.metadata)]
        # Invalidate first; partial/interrupted builds must never be queried.
        _manifest_path().unlink(missing_ok=True)
        for start in range(0, len(pending), BATCH_SIZE):
            batch = pending[start:start+BATCH_SIZE]
            store.add_documents(batch, ids=[d.metadata['chunk_id'] for d in batch])
            if verbose:
                print(f'Embedding progress: {start + len(batch)}/{len(pending)}', flush=True)
        stale = sorted(set(old_map) - expected)
        for start in range(0, len(stale), BATCH_SIZE):
            store.delete(ids=stale[start:start+BATCH_SIZE])
        if fingerprint != corpus_fingerprint():
            raise StaleIndexError('Data changed during indexing; retry indexing.')
        manifest = {'fingerprint': fingerprint, 'embedding_model': EMBEDDING_MODEL,
                    'dimensions': EMBEDDING_DIMENSIONS, 'metric': 'cosine', 'collection': COLLECTION_NAME}
        temporary = _manifest_path().with_suffix('.tmp')
        temporary.write_text(json.dumps(manifest, indent=2))
        temporary.replace(_manifest_path())
        from rag.retriever import clear_retriever_caches
        clear_retriever_caches()
        if verbose:
            print(f'Indexed {len(chunks)} chunks; updated {len(pending)}; removed {len(stale)}.')
        return store


if __name__ == '__main__':
    build_vectorstore()


def print_vectorstore_statistics(
    vectorstore: Chroma
) -> None:
    """Vector DB 저장 현황 출력"""

    stored_data = vectorstore.get(
        include=["metadatas"]
    )

    total_count = len(stored_data["ids"])

    metadatas = stored_data["metadatas"] or []

    source_counts = Counter(
        metadata.get("source", "unknown")
        for metadata in metadatas
        if metadata
    )

    print("\n" + "=" * 60)
    print("[Vector DB 저장 현황]")
    print("=" * 60)

    print(f"Collection : {COLLECTION_NAME}")
    print(f"전체 문서  : {total_count:,}건")

    print("\n[출처별 저장 문서]")

    for source, count in source_counts.items():

        print(f"{source}: {count:,}건")


def test_similarity_search(
    vectorstore: Chroma,
    query: str = "비빔밥의 주요 재료는 무엇인가요?",
    k: int = 3
) -> None:
    """Vector DB 유사도 검색 테스트"""

    print("\n" + "=" * 60)
    print("[Similarity Search 테스트]")
    print("=" * 60)

    print(f"검색 질문: {query}")

    results = vectorstore.similarity_search_with_score(
        query=query,
        k=k
    )

    for index, (doc, score) in enumerate(
        results,
        start=1
    ):

        print("\n" + "-" * 60)

        print(f"검색 순위 : {index}")
        print(f"음식명    : {doc.metadata.get('menu_name')}")
        print(f"데이터 출처: {doc.metadata.get('source')}")
        print(f"Chunk ID  : {doc.metadata.get('chunk_id')}")

        print(f"Cosine Distance: {score:.4f}")

        print("\n[검색 문서]")
        print(doc.page_content)

