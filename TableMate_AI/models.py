import os
from pathlib import Path
from functools import lru_cache

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings


# ==========================================
# 1. 환경 변수 설정
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


# ==========================================
# 2. 모델 설정
# ==========================================

LLM_MODEL = os.getenv("LLM_MODEL", "gpt-6-luna")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536


# ==========================================
# 3. API Key 확인
# ==========================================

def check_api_key():

    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError(
            "OPENAI_API_KEY가 설정되어 있지 않습니다."
        )


# ==========================================
# 4. LLM 모델
# ==========================================

@lru_cache(maxsize=1)
def get_llm() -> ChatOpenAI:

    check_api_key()

    return ChatOpenAI(
        model=LLM_MODEL, timeout=60, max_retries=1
    )


# ==========================================
# 5. Embedding 모델
# ==========================================

@lru_cache(maxsize=1)
def get_embeddings() -> OpenAIEmbeddings:

    check_api_key()

    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        dimensions=EMBEDDING_DIMENSIONS
    )