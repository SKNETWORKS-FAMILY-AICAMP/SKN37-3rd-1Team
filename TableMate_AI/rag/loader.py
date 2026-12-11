from pathlib import Path

import os

import pandas as pd
from langchain_core.documents import Document


# ==========================================
# 1. 경로 설정
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]
from src.config.paths import DATA_DIR, aihub_path

RECIPE_PATH = DATA_DIR / "COOKRCP01_preprocessed.csv"
AIHUB_PATH = aihub_path()   # LangGraph 코어와 같은 파일
MENU800_PATH = DATA_DIR / "menu800.csv"


# ==========================================
# 2. 공통 유틸리티 함수
# ==========================================

def clean_text(value) -> str:
    """결측치 및 불필요한 공백 처리"""

    if pd.isna(value):
        return ""

    return str(value).strip()


def read_csv(file_path: Path, required_columns: list[str]) -> pd.DataFrame:
    """CSV 파일 로드 및 필수 컬럼 검증"""

    if not file_path.is_file():
        raise FileNotFoundError(f"파일을 찾을 수 없습니다: {file_path}")

    df = pd.read_csv(
        file_path,
        encoding="utf-8-sig",
        dtype=str,
        keep_default_na=False
    )

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{file_path.name} 필수 컬럼 누락: {missing_columns}"
        )

    return df


def build_content(fields: dict) -> str:
    """비어 있지 않은 필드만 텍스트로 구성"""

    lines = []

    for label, value in fields.items():
        value = clean_text(value)

        if value:
            lines.append(f"{label}: {value}")

    return "\n".join(lines)


# ==========================================
# 3. 식약처 조리식품 레시피 데이터
# ==========================================

def load_recipe() -> list[Document]:

    required_columns = [
        "source_row_id",
        "RCP_SEQ",
        "RCP_NM",
        "RCP_PAT2",
        "RCP_PARTS_DTLS",
        "RCP_WAY2",
        "cooking_steps",
        "INFO_ENG",
        "INFO_CAR",
        "INFO_PRO",
        "INFO_FAT",
        "INFO_NA",
        "ATT_FILE_NO_MAIN"
    ]

    df = read_csv(RECIPE_PATH, required_columns)

    documents = []

    for _, row in df.iterrows():

        menu_name = clean_text(row["RCP_NM"])

        if not menu_name:
            continue

        # 검색에 사용할 본문
        content = build_content({
            "음식명": menu_name,
            "음식 분류": row["RCP_PAT2"],
            "식재료": row["RCP_PARTS_DTLS"],
            "조리 방법": row["RCP_WAY2"],
            "조리 순서": row["cooking_steps"],
            "열량(kcal)": row["INFO_ENG"],
            "탄수화물(g)": row["INFO_CAR"],
            "단백질(g)": row["INFO_PRO"],
            "지방(g)": row["INFO_FAT"],
            "나트륨(mg)": row["INFO_NA"]
        })

        content += (
            "\n주의: 특정 레시피를 기준으로 한 정보이며, "
            "실제 음식점의 식재료, 조리법 및 영양 정보와 "
            "다를 수 있습니다."
        )

        # 문서 식별번호
        doc_id = f"recipe_{row['source_row_id']}"

        # 부가 정보
        metadata = {
            "doc_id": doc_id,
            "source": "foodsafetykorea",
            "source_type": "recipe",
            "source_url": "https://www.foodsafetykorea.go.kr/api/newDatasetDetail.do?svc_no=COOKRCP01",
            "file_name": RECIPE_PATH.name,
            "menu_name": menu_name,
            "category": clean_text(row["RCP_PAT2"]),
            "recipe_id": clean_text(row["RCP_SEQ"]),
            "source_row_id": clean_text(row["source_row_id"]),
            "image_url": clean_text(row["ATT_FILE_NO_MAIN"])
        }

        documents.append(
            Document(
                page_content=content,
                metadata=metadata
            )
        )

    return documents


# ==========================================
# 4. AI Hub 관광 음식메뉴판 데이터
# ==========================================

def load_aihub() -> list[Document]:

    required_columns = [
        "food_name_ko",
        "food_name_en",
        "food_type",
        "food_subtype",
        "spicy_level",
        "source_url",
        "rag_text"
    ]

    df = read_csv(AIHUB_PATH, required_columns)

    # 같은 내용(rag_text)이 중복된 행은 하나만 남긴다(팀장님 수정 반영)
    df = df.drop_duplicates(subset=["rag_text"], keep="first")

    documents = []

    for row_no, (_, row) in enumerate(df.iterrows()):

        menu_name = clean_text(row["food_name_ko"])

        # 전처리 과정에서 생성한 RAG용 텍스트 사용
        content = clean_text(row["rag_text"])

        if not menu_name or not content:
            continue

        # 문자열로 저장된 줄바꿈 복원
        content = content.replace("\\n", "\n")

        doc_id = f"aihub_{row_no}"          # 정제 파일에는 annotation_id 가 없어 행 번호로 식별한다

        metadata = {
            "doc_id": doc_id,
            "source": "aihub",
            "source_type": "menu_annotation",
            "file_name": AIHUB_PATH.name,
            "menu_name": menu_name,
            "menu_name_en": clean_text(row["food_name_en"]),
            "category": clean_text(row["food_type"]),
            "subcategory": clean_text(row["food_subtype"]),
            "spicy_level": clean_text(row["spicy_level"]),
            "source_url": clean_text(row["source_url"])
        }

        documents.append(
            Document(
                page_content=content,
                metadata=metadata
            )
        )

    return documents


# ==========================================
# 5. 한식 메뉴 외국어 표기 800선
# ==========================================

def load_menu800() -> list[Document]:

    required_columns = [
        "no",
        "category",
        "ko_name",
        "roman",
        "ko_desc",
        "en_name",
        "en_desc",
        "ja_name",
        "ja_desc",
        "zh_s_name",
        "zh_s_desc",
        "zh_t_name",
        "zh_t_desc"
    ]

    df = read_csv(MENU800_PATH, required_columns)

    documents = []

    for _, row in df.iterrows():

        menu_name = clean_text(row["ko_name"])

        if not menu_name:
            continue

        content = build_content({
            "음식명": menu_name,
            "로마자": row["roman"],
            "음식 분류": row["category"],
            "한국어 설명": row["ko_desc"],

            "English Name": row["en_name"],
            "English Description": row["en_desc"],

            "日本語メニュー名": row["ja_name"],
            "日本語説明": row["ja_desc"],

            "简体中文名称": row["zh_s_name"],
            "简体中文说明": row["zh_s_desc"],

            "繁體中文名稱": row["zh_t_name"],
            "繁體中文說明": row["zh_t_desc"]
        })

        doc_id = f"menu800_{row['no']}"

        metadata = {
            "doc_id": doc_id,
            "source": "menu800",
            "source_type": "menu_description",
            "source_url": "https://data.mafra.go.kr/opendata/data/indexOpenDataDetail.do?data_id=20240725000000002598",
            "file_name": MENU800_PATH.name,
            "menu_name": menu_name,
            "menu_name_en": clean_text(row["en_name"]),
            "category": clean_text(row["category"]),
            "menu_id": clean_text(row["no"])
        }

        documents.append(
            Document(
                page_content=content,
                metadata=metadata
            )
        )

    return documents


# ==========================================
# 6. 전체 데이터 로드 및 통합
# ==========================================

def load_documents(verbose: bool = True) -> list[Document]:
    """전체 CSV 데이터를 Document 리스트로 통합"""

    recipe_docs = load_recipe()
    aihub_docs = load_aihub()
    menu800_docs = load_menu800()

    documents = recipe_docs + aihub_docs + menu800_docs

    if not documents:
        raise ValueError("로드된 Document가 없습니다.")

    # 문서 ID 중복 검증
    doc_ids = [
        doc.metadata["doc_id"]
        for doc in documents
    ]

    if len(doc_ids) != len(set(doc_ids)):
        raise ValueError("중복된 문서 ID가 존재합니다.")

    if verbose:

        print("=" * 60)
        print("[데이터 로드 완료]")
        print("=" * 60)

        print(f"식약처 레시피     : {len(recipe_docs):,}건")
        print(f"AI Hub 메뉴판     : {len(aihub_docs):,}건")
        print(f"한식 메뉴 800선   : {len(menu800_docs):,}건")
        print("-" * 60)
        print(f"전체 Document    : {len(documents):,}건")
        print("=" * 60)

    return documents


# ==========================================
# 7. Loader 테스트
# ==========================================

if __name__ == "__main__":

    documents = load_documents()

    # 데이터 출처별 샘플 출력
    for source in ["foodsafetykorea", "aihub", "menu800"]:

        sample = next(
            (
                doc for doc in documents
                if doc.metadata["source"] == source
            ),
            None
        )

        if sample is None:
            continue

        print(f"\n{'=' * 60}")
        print(f"[{source} 샘플 Document]")
        print("=" * 60)

        print("\n[Page Content]")
        print(sample.page_content)

        print("\n[Metadata]")

        for key, value in sample.metadata.items():
            print(f"{key}: {value}")

    # 문서 길이 확인
    lengths = [
        len(doc.page_content)
        for doc in documents
    ]

    print(f"\n{'=' * 60}")
    print("[문서 길이 통계]")
    print("=" * 60)

    print(f"최소 길이: {min(lengths):,}자")
    print(f"최대 길이: {max(lengths):,}자")
    print(f"평균 길이: {sum(lengths) / len(lengths):,.1f}자")
