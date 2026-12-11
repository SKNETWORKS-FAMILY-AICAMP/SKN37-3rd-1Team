from langchain_core.documents import Document


# ==========================================
# 1. Filtering 설정
# ==========================================

MIN_SCORE = 70

FINAL_TOP_K = 5


# ==========================================
# 2. 점수 기반 문서 필터링
# ==========================================

def filter_documents_by_score(
    documents: list[Document],
    min_score: float = MIN_SCORE,
    top_k: int = FINAL_TOP_K,
    verbose: bool = False
) -> list[Document]:
    """관련성이 낮은 문서 제거"""

    if not 0 <= min_score <= 100:
        raise ValueError(
            "min_score는 0~100 사이여야 합니다."
        )

    if top_k <= 0:
        raise ValueError(
            "top_k는 1 이상이어야 합니다."
        )

    filtered_docs = []

    for doc in documents:

        score = doc.metadata.get("rerank_score")

        # 점수가 없는 문서 제외
        if score is None:
            continue

        # 잘못된 점수 제외
        if not isinstance(score, (int, float)):
            continue

        if not 0 <= score <= 100:
            continue

        # 최소 관련성 점수 이상인 문서만 유지
        if score >= min_score:

            filtered_docs.append(doc)

    # 관련성 점수 내림차순 정렬
    filtered_docs.sort(
        key=lambda doc: doc.metadata["rerank_score"],
        reverse=True
    )

    # 기준을 통과한 전체 문서 수
    passed_count = len(filtered_docs)

    # 최종 Top K 선택
    results = filtered_docs[:top_k]

    if verbose:

        print("\n" + "=" * 60)
        print("[문서 필터링 결과]")
        print("=" * 60)

        print(f"최소 관련성 점수 : {min_score}")
        print(f"입력 문서 수     : {len(documents)}건")
        print(f"기준 통과 문서   : {passed_count}건")
        print(f"기준 미달/미평가 : {len(documents) - passed_count}건")
        print(f"Top K 제외 문서  : {passed_count - len(results)}건")
        print(f"최종 문서 수     : {len(results)}건")

        if not results:

            print(
                "\n관련성 기준을 충족하는 "
                "문서가 없습니다."
            )

        for rank, doc in enumerate(
            results,
            start=1
        ):

            print(
                f"{rank}. "
                f"{doc.metadata.get('menu_name', '')} "
                f"({doc.metadata['rerank_score']}점)"
            )

    return results


# ==========================================
# 3. 실행 테스트
# ==========================================

if __name__ == "__main__":

    from rag.multi_query import multi_query_search
    from rag.rerank import rerank_documents

    question = input("질문 입력: ").strip()

    # 검색
    documents = multi_query_search(
        question=question,
        top_k=10,
        verbose=True
    )

    # 재정렬
    reranked_docs = rerank_documents(
        query=question,
        documents=documents,
        verbose=True
    )

    # 필터링
    filtered_docs = filter_documents_by_score(
        documents=reranked_docs,
        min_score=70,
        top_k=5,
        verbose=True
    )

    # 최종 문서 출력
    for doc in filtered_docs:

        print("\n" + "-" * 60)

        print(doc.page_content)
