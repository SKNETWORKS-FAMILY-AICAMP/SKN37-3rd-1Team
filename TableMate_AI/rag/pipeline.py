import time

from dataclasses import dataclass, field

from langchain_core.documents import Document

from rag.query_rewrite import rewrite_query

from rag.multi_query import (
    generate_queries,
    fuse_search_results,
    remove_duplicate_queries
)

from rag.retriever import retrieve_documents

from rag.rerank import rerank_documents

from rag.filter_documents_by_score import (
    filter_documents_by_score
)


# ==========================================
# 1. Pipeline 설정
# ==========================================

NUM_QUERIES = 3

PER_QUERY_K = 10

CANDIDATE_TOP_K = 10

FINAL_TOP_K = 5

MIN_RERANK_SCORE = 70


# ==========================================
# 2. RAG 반환 결과 구조
# ==========================================

@dataclass
class RAGResult:

    question: str

    rewritten_query: str

    queries: list[str] = field(
        default_factory=list
    )

    documents: list[Document] = field(
        default_factory=list
    )

    context: str = ""

    sources: list[dict] = field(
        default_factory=list
    )

    retrieved_count: int = 0

    reranked_count: int = 0

    filtered_count: int = 0

    elapsed_time: float = 0.0

    status: str = "ok"

    error: str = ""

    candidates: list[Document] = field(default_factory=list)
    reranked_documents: list[Document] = field(default_factory=list)


# ==========================================
# 3. LLM 입력용 Context 생성
# ==========================================

def build_context(
    documents: list[Document]
) -> str:

    if not documents:
        return ""

    contexts = []

    for index, doc in enumerate(
        documents,
        start=1
    ):

        metadata = doc.metadata

        context = (
            f"[문서 {index}]\n"
            f"음식명: {metadata.get('menu_name', '')}\n"
            f"데이터 출처: {metadata.get('source', '')}\n"
            f"문서 ID: {metadata.get('chunk_id', '')}\n"
            f"{doc.page_content}"
        )

        contexts.append(context)

    return "\n\n".join(contexts)


# ==========================================
# 4. 검색 결과 출처 정리
# ==========================================

def build_sources(
    documents: list[Document]
) -> list[dict]:

    sources = []

    for doc in documents:

        metadata = doc.metadata

        sources.append({
            "menu_name": metadata.get(
                "menu_name", ""
            ),
            "menu_name_en": metadata.get(
                "menu_name_en", ""
            ),
            "source": metadata.get(
                "source", ""
            ),
            "source_type": metadata.get(
                "source_type", ""
            ),
            "source_url": metadata.get(
                "source_url", ""
            ),
            "file_name": metadata.get(
                "file_name", ""
            ),
            "chunk_id": metadata.get(
                "chunk_id", ""
            ),
            "image_url": metadata.get(
                "image_url", ""
            ),
            "rerank_score": metadata.get(
                "rerank_score"
            )
        })

    return sources


# ==========================================
# 5. 전체 RAG Pipeline
# ==========================================

def run_rag_pipeline(
    question: str,
    menu_name: str = "",
    chat_history: str = "",
    use_rewrite: bool = True,
    use_multi_query: bool = False,
    use_rerank: bool = True,
    num_queries: int = NUM_QUERIES,
    per_query_k: int = PER_QUERY_K,
    candidate_top_k: int = CANDIDATE_TOP_K,
    final_top_k: int = FINAL_TOP_K,
    min_score: float = MIN_RERANK_SCORE,
    verbose: bool = False,
    previous_queries: list[str] | None = None,
    retry_query: str = ""
) -> RAGResult:

    start_time = time.perf_counter()

    question = question.strip()
    menu_name = menu_name.strip()

    if not question:
        raise ValueError("질문이 비어 있습니다.")

    if min(per_query_k, candidate_top_k, final_top_k) <= 0:
        raise ValueError("검색 문서 개수는 1 이상이어야 합니다.")

    if not 0 <= min_score <= 100:
        raise ValueError("min_score는 0~100 사이여야 합니다.")

    if num_queries < 0:
        raise ValueError("num_queries는 0 이상이어야 합니다.")

    # --------------------------------------
    # STEP 1. Query Rewrite
    # --------------------------------------

    if retry_query:

        rewritten_query = retry_query.strip()

    elif use_rewrite:

        rewritten_query = rewrite_query(
            question=question,
            menu_name=menu_name,
            chat_history=chat_history
        )

    else:

        rewritten_query = " ".join(
            part for part in [menu_name, question]
            if part
        )

    if verbose:

        print("\n" + "=" * 60)
        print("[STEP 1. Query Rewrite]")
        print("=" * 60)

        print(f"원본 질문: {question}")
        print(f"재작성 질문: {rewritten_query}")

    # --------------------------------------
    # STEP 2. Multi Query 생성
    # --------------------------------------

    if use_multi_query:

        queries = generate_queries(
            rewritten_query=rewritten_query,
            original_question=question,
            menu_name=menu_name,
            num_queries=num_queries
        )

    else:

        queries = [rewritten_query]

    if verbose:

        print("\n" + "=" * 60)
        print("[STEP 2. Multi Query]")
        print("=" * 60)

        for index, query in enumerate(
            queries,
            start=1
        ):
            print(f"{index}. {query}")

    # Retry never searches a normalized query used by an earlier attempt.
    seen_queries = {" ".join(q.casefold().split()) for q in (previous_queries or [])}
    queries = [q for q in remove_duplicate_queries(queries) if " ".join(q.casefold().split()) not in seen_queries]

    # --------------------------------------
    # STEP 3. Hybrid Search
    # --------------------------------------

    ranked_lists = []

    for query in queries:

        retrieved_docs = retrieve_documents(
            query=query,
            search_type="hybrid",
            top_k=per_query_k,
            menu_name=menu_name
        )

        ranked_lists.append(retrieved_docs)

    # --------------------------------------
    # STEP 4. Multi Query RRF 통합
    # --------------------------------------

    candidates = fuse_search_results(
        ranked_lists=ranked_lists,
        top_k=candidate_top_k
    )

    retrieved_count = len(candidates)

    result = RAGResult(
        question=question,
        rewritten_query=rewritten_query,
        queries=queries,
        retrieved_count=retrieved_count,
        candidates=candidates
    )

    if verbose:

        print("\n" + "=" * 60)
        print("[STEP 3~4. Hybrid Search + RRF]")
        print("=" * 60)

        print(f"검색어 개수: {len(queries)}개")
        print(f"통합 후보 문서: {retrieved_count}건")

    # 검색 결과 없음
    if not candidates:

        result.status = "no_context"

        result.elapsed_time = (
            time.perf_counter() - start_time
        )

        return result

    # --------------------------------------
    # STEP 5. Reranking
    # --------------------------------------

    if use_rerank:

        try:

            reranked_docs = rerank_documents(
                query=rewritten_query,
                documents=candidates,
                menu_name=menu_name,
                top_k=candidate_top_k,
                verbose=verbose
            )

        except Exception as e:

            # 평가 실패 시 임의 점수를 부여하지 않음
            result.status = "rerank_error"
            result.error = type(e).__name__

            result.elapsed_time = (
                time.perf_counter() - start_time
            )

            if verbose:
                print(f"Reranking 실패: {result.error}")

            return result

        result.reranked_documents = reranked_docs
        result.reranked_count = len(reranked_docs)

        # ----------------------------------
        # STEP 6. Score Filtering
        # ----------------------------------

        filtered_docs = filter_documents_by_score(
            documents=reranked_docs,
            min_score=min_score,
            top_k=final_top_k,
            verbose=verbose
        )

    else:

        # 성능 비교를 위한 Rerank 비활성화
        # Rerank 점수가 없으므로 Score Filter도 생략
        filtered_docs = candidates[:final_top_k]

    # --------------------------------------
    # STEP 7. Context 및 출처 생성
    # --------------------------------------

    result.documents = filtered_docs

    result.context = build_context(
        filtered_docs
    )

    result.sources = build_sources(
        filtered_docs
    )

    result.filtered_count = len(filtered_docs)

    result.elapsed_time = (
        time.perf_counter() - start_time
    )

    if not filtered_docs:

        result.status = "no_context"

    elif not use_rerank:

        result.status = "unreranked"

    # --------------------------------------
    # STEP 8. 최종 실행 결과
    # --------------------------------------

    if verbose:

        print("\n" + "=" * 60)
        print("[RAG Pipeline 완료]")
        print("=" * 60)

        print(f"처리 상태     : {result.status}")
        print(f"검색어 개수   : {len(queries)}개")
        print(f"후보 문서 수  : {result.retrieved_count}건")
        print(f"재정렬 문서 수: {result.reranked_count}건")
        print(f"최종 문서 수  : {result.filtered_count}건")
        print(f"Context 길이  : {len(result.context):,}자")
        print(f"처리 시간     : {result.elapsed_time:.2f}초")

    return result


# ==========================================
# 6. 실행 테스트
# ==========================================

if __name__ == "__main__":

    print("=" * 60)
    print("[TableMate AI RAG Pipeline]")
    print("=" * 60)

    while True:

        question = input(
            "\n질문 입력 (종료: exit): "
        ).strip()

        if question.lower() == "exit":
            break

        if not question:
            continue

        menu_name = input(
            "선택한 메뉴명 (없으면 Enter): "
        ).strip()

        try:

            result = run_rag_pipeline(
                question=question,
                menu_name=menu_name,
                use_rewrite=True,
                use_multi_query=True,
                use_rerank=True,
                verbose=True
            )

            print("\n" + "=" * 60)
            print("[최종 Context]")
            print("=" * 60)

            print(
                result.context
                or "답변에 활용할 수 있는 문서가 없습니다."
            )

            print("\n[데이터 출처]")

            for source in result.sources:
                print(source)

        except Exception as e:

            print(
                f"Pipeline 실행 실패: "
                f"{type(e).__name__}: {e}"
            )
