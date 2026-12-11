from dataclasses import dataclass
from typing import Callable, Any


@dataclass(frozen=True)
class Services:
    """외부 의존성 주입 지점(테스트/운영 교체용).

    pipeline: RAG 담당 rag.pipeline.run_rag_pipeline 과 같은 호출 규약의 함수 (기본: 실제 파이프라인)
    llm:      LangChain 채팅 모델(invoke 가능). None 이면 .env 설정(OPENAI_API_KEY, LLM_MODEL)으로 생성하고,
              키가 없으면 'LLM 미연결' 모드(데이터 원문 답변)로 동작한다.
    vision:   async recognize_menu(image_bytes) -> OCRResult 를 가진 OCR 공급자
    """
    pipeline: Callable | None = None
    llm: Any = "default"
    vision: Any = None
    use_semantic: bool = True       # False 면 RAG 검색 없이 이름 기반(데이터 직접 조회)만 사용

    def retrieve(self, **kwargs):
        if self.pipeline is not None:
            return self.pipeline(**kwargs)
        from rag.pipeline import run_rag_pipeline
        return run_rag_pipeline(**kwargs)
