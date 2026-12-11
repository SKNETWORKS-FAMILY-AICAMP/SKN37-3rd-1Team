"""Existing Kiwi/BM25 + Chroma weighted RRF, with separate diagnostics."""
from functools import lru_cache
from collections import defaultdict

from kiwipiepy import Kiwi
from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever
from rag.vectorstore import load_vectorstore
from rag.corpus import corpus_fingerprint

DENSE_K = SPARSE_K = FINAL_K = 10
DENSE_WEIGHT, SPARSE_WEIGHT = 0.6, 0.4
RRF_C = 60


@lru_cache(maxsize=1)
def get_tokenizer() -> Kiwi:
    return Kiwi()


def tokenize(text: str) -> list[str]:
    return [t.form for t in get_tokenizer().tokenize(text.lower())
            if not t.tag.startswith(('J', 'E', 'S')) or t.tag in ('SL', 'SH', 'SN')]


@lru_cache(maxsize=1)
def _documents(version: str) -> tuple[Document, ...]:
    stored = load_vectorstore().get(include=['documents', 'metadatas'])
    docs = []
    for ident, content, meta in zip(stored['ids'], stored['documents'], stored['metadatas']):
        if content:
            docs.append(Document(page_content=content, metadata={**(meta or {}), 'chunk_id': ident}))
    if not docs:
        raise ValueError('No indexed documents.')
    return tuple(docs)


def get_documents() -> list[Document]:
    load_vectorstore()  # Validate manifest even when BM25 cache is populated.
    return list(_documents(corpus_fingerprint()))


@lru_cache(maxsize=1)
def _sparse(version: str):
    return BM25Retriever.from_documents(list(_documents(version)), preprocess_func=tokenize, k=SPARSE_K)


def get_sparse_retriever():
    load_vectorstore()
    return _sparse(corpus_fingerprint())


def get_dense_retriever():
    return load_vectorstore().as_retriever(search_type='similarity', search_kwargs={'k': DENSE_K})


def clear_retriever_caches():
    _documents.cache_clear()
    _sparse.cache_clear()


def _menu_names(menu_name):
    from menuvision.normalize import load_alias_rules
    canon = load_alias_rules().canon
    names = sorted({d.metadata.get('menu_name') for d in get_documents()
                    if canon(d.metadata.get('menu_name', '')) == canon(menu_name)})
    return names or [menu_name]


def _dense(query, menu_name: str = ""):
    docs = []
    names = _menu_names(menu_name) if menu_name else []
    scope = {'filter': {'menu_name': names[0] if len(names) == 1 else {'$in': names}}} if names else {}
    for doc, distance in load_vectorstore().similarity_search_with_score(query, k=DENSE_K, **scope):
        docs.append(Document(page_content=doc.page_content, id=doc.id,
                             metadata={**doc.metadata, 'cosine_distance': float(distance)}))
    return docs


def _weighted_rrf(lists, weights):
    scores, docs, metadata = defaultdict(float), {}, {}
    for hits, weight in zip(lists, weights):
        seen = set()
        for rank, doc in enumerate(hits, 1):
            ident = doc.metadata.get('chunk_id') or doc.id or doc.page_content
            if ident in seen:
                continue
            seen.add(ident)
            scores[ident] += weight / (RRF_C + rank)
            docs[ident] = doc
            metadata.setdefault(ident, {}).update(doc.metadata)
    return [Document(page_content=docs[i].page_content, id=docs[i].id,
                     metadata={**metadata[i], 'hybrid_rrf_score': scores[i]})
            for i in sorted(scores, key=scores.get, reverse=True)]


def _sparse_hits(query, menu_name: str = ""):
    sparse = get_sparse_retriever()
    if not menu_name:
        return sparse.invoke(query)
    # Preserve the existing full-corpus BM25 statistics and scores. Select eligible
    # documents BEFORE Top-K; filtering only the old Top-10 loses exact-menu evidence.
    ranked = sparse.model_copy(update={"k": len(sparse.docs)}).invoke(query)
    eligible = set(_menu_names(menu_name))
    return [doc for doc in ranked if doc.metadata.get("menu_name") in eligible][:SPARSE_K]


def get_hybrid_retriever(menu_name: str = ""):
    # Preserve invoke interface without relying on EnsembleRetriever's private score implementation.
    from langchain_core.runnables import RunnableLambda
    return RunnableLambda(lambda q: _weighted_rrf([_dense(q, menu_name), _sparse_hits(q, menu_name)],
                                                 [DENSE_WEIGHT, SPARSE_WEIGHT]))


def retrieve_documents(query: str, search_type: str = 'hybrid', top_k: int = FINAL_K,
                       menu_name: str = '') -> list[Document]:
    if not query.strip() or top_k <= 0:
        raise ValueError('Query must be nonempty and top_k positive.')
    menu_name = menu_name.strip()
    if search_type == 'dense':
        docs = _dense(query, menu_name)
    elif search_type == 'sparse':
        docs = _sparse_hits(query, menu_name)
    elif search_type == 'hybrid':
        docs = get_hybrid_retriever(menu_name).invoke(query)
    else:
        raise ValueError('search_type must be dense, sparse or hybrid.')
    return docs[:top_k]


def print_search_results(
    documents: list[Document],
    title: str,
    show_content: bool = False
) -> None:
    """검색 결과 확인"""

    print("\n" + "=" * 60)
    print(f"[{title}]")
    print("=" * 60)

    print(f"검색 문서 수: {len(documents)}건")

    for rank, doc in enumerate(documents, start=1):

        metadata = doc.metadata

        print("\n" + "-" * 60)

        print(f"검색 순위 : {rank}")
        print(f"음식명    : {metadata.get('menu_name', '')}")
        print(f"영문명    : {metadata.get('menu_name_en', '')}")
        print(f"출처      : {metadata.get('source', '')}")
        print(f"Chunk ID  : {metadata.get('chunk_id', '')}")

        if show_content:

            print("\n[문서 내용]")
            print(doc.page_content)


def test_retriever(
    query: str,
    top_k: int = 5
) -> None:
    """Dense, Sparse, Hybrid 검색 결과 비교"""

    print("\n" + "=" * 60)
    print("[Retriever 검색 테스트]")
    print("=" * 60)

    print(f"검색 질문: {query}")

    # Dense Search
    dense_docs = retrieve_documents(
        query=query,
        search_type="dense",
        top_k=top_k
    )

    print_search_results(
        dense_docs,
        title="Dense Search"
    )

    # Sparse Search
    sparse_docs = retrieve_documents(
        query=query,
        search_type="sparse",
        top_k=top_k
    )

    print_search_results(
        sparse_docs,
        title="Sparse Search"
    )

    # Hybrid Search
    hybrid_docs = retrieve_documents(
        query=query,
        search_type="hybrid",
        top_k=top_k
    )

    print_search_results(
        hybrid_docs,
        title="Hybrid Search",
        show_content=True
    )

