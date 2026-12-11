"""화면(web/index.html)과 Vision 을 잇는 작은 서버. (Streamlit 없이 화면을 띄우고 싶을 때)

    python -m menuvision.server            # http://127.0.0.1:8000 에서 화면이 열린다

보통은 `streamlit run app.py` 로 띄운다. 두 방법 모두 같은 화면 파일과 같은 처리 함수(service.py)를 쓴다.

| 주소 | 하는 일 |
|---|---|
| GET  /                 | 화면 (web/index.html) |
| GET  /api/health       | 서버 상태, 엔진 이름. 화면이 이 주소로 '연결 모드'인지 '데모 모드'인지 정한다 |
| POST /api/menu/read    | 메뉴판 사진(file) → 메뉴 줄과 자료에서 찾은 요리 |
| POST /api/menu/match   | 이름 목록 → 자료에서 다시 찾기 (사용자가 이름을 고쳤을 때) |
| POST /api/dishes       | 저장된 요리를 분류별로 보기, 이름으로 찾기 (사진 없이 골라 주문할 때) |
| GET  /photos/…         | 요리 사진 (web/photos 폴더의 그림 파일만) |

화면의 "AI에게 묻기"는 /api/chat 이 있으면 그것을 쓴다. 그 주소는 RAG 담당이 만든다 (형식은 docs/web.md).
오류는 화면이 사용자의 언어로 안내할 수 있도록 종류(code)와 함께 돌려준다.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from . import service
from .image import ImageError
from .pipeline import MenuVision
from .reader import ReaderError
from .service import MAX_NAMES
from .settings import ROOT, ConfigError, get_settings

logger = logging.getLogger("menuvision.server")
WEB_PAGE = ROOT / "web" / "index.html"


class MatchRequest(BaseModel):
    names: list[str] = Field(default_factory=list, max_length=MAX_NAMES)


class BrowseRequest(BaseModel):
    categories: list[str] = Field(default_factory=list, max_length=service.MAX_CATEGORIES)
    query: str = Field(default="", max_length=200)
    popular: bool = False
    mention: str = Field(default="", max_length=500)  # 자유롭게 쓴 글. 그 안의 요리를 수집한 전체 자료에서 찾는다


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(vision: MenuVision | None = None, page: Path = WEB_PAGE) -> FastAPI:
    """서버를 만든다. vision 을 넘기지 않으면 처음 필요할 때 .env 설정대로 만든다."""
    app = FastAPI(title="Menu Vision", docs_url="/api/docs", redoc_url=None)
    state: dict[str, Any] = {"vision": vision, "error": ""}

    def get_vision() -> MenuVision | None:
        if state["vision"] is None and not state["error"]:
            try:
                state["vision"] = MenuVision.from_settings()
            except ConfigError as exc:
                state["error"] = str(exc)
                logger.error("설정 오류: %s", exc)
        return state["vision"]

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        if not page.is_file():
            return HTMLResponse("<p>web/index.html 이 없습니다. <code>python tools/build_web.py</code> 를 실행해 주세요.</p>", status_code=500)
        return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return service.health(get_vision(), state["error"], chat=get_vision() is not None)  # RAG 담당이 /api/chat 을 붙이면 chat=True 로

    @app.post("/api/menu/read")
    def read_menu(file: UploadFile = File(...)) -> Any:
        ready = get_vision()
        if ready is None:
            return _error(503, "config", state["error"])
        limit = int(ready.settings.max_image_mb * 1_000_000)
        data = file.file.read(limit + 1)
        try:
            return service.read_menu(ready, data)
        except ImageError as exc:
            return _error(400, "image", str(exc))
        except ReaderError as exc:
            return _error(502, "reader", str(exc))
        except Exception:
            logger.exception("메뉴판 읽기 중 예상하지 못한 오류")
            return _error(500, "unknown", "메뉴판을 읽는 중 문제가 생겼습니다.")

    @app.post("/api/menu/match")
    def match_names(request: MatchRequest) -> Any:
        ready = get_vision()
        if ready is None:
            return _error(503, "config", state["error"])
        return service.match_names(ready, request.names)

    @app.post("/api/dishes")
    def browse_dishes(request: BrowseRequest) -> Any:
        ready = get_vision()
        if ready is None:
            return _error(503, "config", state["error"])
        if request.mention.strip():
            return service.find_dishes(ready, request.mention)
        return service.browse_dishes(ready, request.categories, request.query, request.popular)

    @app.post("/api/chat")
    def chat(payload: dict) -> Any:
        ready = get_vision()
        if ready is None:
            return _error(503, "config", state["error"])
        from src.integration.chat import ChatAdapter
        if "chat" not in state:
            state["chat"] = ChatAdapter(ready)
        try:
            data = service.chat_data(state["chat"](payload))  # {"text": …, "sources": […]} — Streamlit 으로 띄웠을 때와 같은 모양
        except Exception:
            logger.exception("Chat failed")
            return _error(500, "chat", "Could not generate an answer")
        return data if data is not None else _error(500, "chat", "Could not generate an answer")

    @app.get("/photos/{name:path}")
    def photo(name: str) -> Any:
        path = service.PHOTOS.path_for(name)  # 폴더 밖의 파일이나 그림이 아닌 파일은 내주지 않는다
        if path is None:
            return JSONResponse({"error": {"code": "not_found", "message": "사진이 없습니다."}}, status_code=404)
        return FileResponse(path, headers={"Cache-Control": "public, max-age=3600"})

    return app


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()  # .env 를 먼저 읽는다
    host = os.getenv("VISION_HOST") or "127.0.0.1"
    port = int(os.getenv("VISION_PORT") or "8000")
    print(f"화면: http://{host}:{port}   (엔진: {settings.engine}, 자료: {settings.data_dir})")
    uvicorn.run(create_app(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
