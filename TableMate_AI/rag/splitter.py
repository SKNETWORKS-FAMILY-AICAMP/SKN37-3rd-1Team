# 현재 최대 길이 1081 자  -> 지금 데이터에서는 분할 X
from collections import Counter

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.loader import load_documents


# ==========================================
# 1. Chunk 설정
# ==========================================

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 100


# ==========================================
# 2. Text Splitter 생성
# ==========================================

def create_splitter(
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP
) -> RecursiveCharacterTextSplitter:
    """문서 분할기 생성"""

    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=[
            "\n\n",
            "\n",
            ". ",
            "。", 
            " ",
            ""
        ]
    )


# ==========================================
# 3. Document 분할
# ==========================================

def split_documents(
    documents: list[Document],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    verbose: bool = True
) -> list[Document]:
    """긴 문서만 분할하고 짧은 문서는 유지"""

    if not documents:
        raise ValueError("분할할 Document가 없습니다.")

    splitter = create_splitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )

    chunks = []

    preserved_count = 0
    split_count = 0
    skipped_count = 0

    for doc in documents:

        content = doc.page_content.strip()

        # 빈 문서 제외
        if not content:
            skipped_count += 1
            continue

        # 기존 문서 ID 가져오기
        doc_id = doc.metadata["doc_id"]

        # Chunk Size 이하인 문서는 유지
        if len(content) <= chunk_size:

            split_contents = [content]

            preserved_count += 1

        # Chunk Size 초과 문서만 분할
        else:

            split_contents = splitter.split_text(content)

            split_count += 1

        total_chunks = len(split_contents)

        # Chunk별 Document 생성
        for index, chunk_content in enumerate(split_contents):

            # 기존 메타데이터 복사
            metadata = doc.metadata.copy()

            # Chunk 메타데이터 추가
            metadata.update({
                "parent_doc_id": doc_id,
                "chunk_id": f"{doc_id}_chunk_{index:03d}",
                "chunk_index": index,
                "total_chunks": total_chunks,
                "chunk_length": len(chunk_content)
            })

            chunk = Document(
                page_content=chunk_content,
                metadata=metadata
            )

            chunks.append(chunk)

    if not chunks:
        raise ValueError("생성된 Chunk가 없습니다.")

    # Chunk ID 중복 확인
    chunk_ids = [
        chunk.metadata["chunk_id"]
        for chunk in chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("중복된 Chunk ID가 존재합니다.")

    if verbose:

        print("=" * 60)
        print("[문서 분할 완료]")
        print("=" * 60)

        print(f"원본 Document : {len(documents):,}건")
        print(f"원본 유지     : {preserved_count:,}건")
        print(f"분할된 문서   : {split_count:,}건")
        print(f"제외된 문서   : {skipped_count:,}건")
        print(f"최종 Chunk    : {len(chunks):,}건")

        print("-" * 60)

        print(f"Chunk Size    : {chunk_size:,}")
        print(f"Chunk Overlap : {chunk_overlap:,}")

    return chunks


# ==========================================
# 4. Chunk 길이 및 출처별 통계
# ==========================================

def print_chunk_statistics(
    chunks: list[Document]
) -> None:
    """분할된 문서의 통계 출력"""

    if not chunks:
        print("생성된 Chunk가 없습니다.")
        return

    lengths = [
        len(chunk.page_content)
        for chunk in chunks
    ]

    print("\n" + "=" * 60)
    print("[Chunk 길이 통계]")
    print("=" * 60)

    print(f"최소 길이 : {min(lengths):,}자")
    print(f"최대 길이 : {max(lengths):,}자")
    print(f"평균 길이 : {sum(lengths) / len(lengths):,.1f}자")

    # 출처별 Chunk 개수
    source_counts = Counter(
        chunk.metadata.get("source", "unknown")
        for chunk in chunks
    )

    print("\n" + "=" * 60)
    print("[데이터 출처별 Chunk 개수]")
    print("=" * 60)

    for source, count in source_counts.items():

        print(f"{source}: {count:,}건")


# ==========================================
# 5. Loader + Splitter 통합
# ==========================================

def load_and_split_documents(
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    verbose: bool = True
) -> list[Document]:
    """원본 데이터 로드 및 문서 분할"""

    documents = load_documents(
        verbose=verbose
    )

    chunks = split_documents(
        documents=documents,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        verbose=verbose
    )

    return chunks


# ==========================================
# 6. Splitter 테스트
# ==========================================

if __name__ == "__main__":

    chunks = load_and_split_documents()

    print_chunk_statistics(chunks)

    # 첫 번째 Chunk 샘플 확인
    sample = chunks[0]

    print("\n" + "=" * 60)
    print("[Chunk 샘플]")
    print("=" * 60)

    print("\n[Page Content]")
    print(sample.page_content)

    print("\n[Metadata]")

    for key, value in sample.metadata.items():

        print(f"{key}: {value}")
