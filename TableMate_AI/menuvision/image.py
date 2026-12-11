"""사진 준비 — 열기, 방향 바로잡기, 크기 줄이기, 전송용 인코딩.

사진은 메모리에서만 다루고 디스크에 저장하지 않는다 (메뉴판 사진에 사람이 찍혀 있을 수 있다).
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError

from .settings import Settings

try:  # 아이폰의 HEIC 사진 — pillow-heif 를 설치했을 때만 열 수 있다
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:
    HEIC_SUPPORTED = False

MIN_SIDE = 64
JPEG_QUALITY = 85


class ImageError(ValueError):
    """사진을 쓸 수 없을 때. 메시지는 사용자에게 그대로 보여 줘도 되는 문장으로 쓴다."""


@dataclass
class PreparedImage:
    image: Image.Image  # RGB, 방향 보정·축소 완료
    original_size: tuple[int, int]
    name: str = ""
    bytes_in: int = 0

    @property
    def size(self) -> tuple[int, int]:
        return self.image.size

    def to_jpeg_bytes(self, quality: int = JPEG_QUALITY) -> bytes:
        buffer = io.BytesIO()
        self.image.save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()

    def to_data_url(self) -> str:
        """LLM 에 보낼 data URL. EXIF(촬영 위치 등)는 다시 인코딩하면서 빠진다."""
        return "data:image/jpeg;base64," + base64.b64encode(self.to_jpeg_bytes()).decode("ascii")

    def info(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "original_size": list(self.original_size),
            "sent_size": list(self.size),
            "bytes_in": self.bytes_in,
        }


def _read_bytes(source: Any, limit: int) -> tuple[bytes, str]:
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.is_file():
            raise ImageError(f"사진 파일을 찾을 수 없습니다: {path}")
        if path.stat().st_size > limit:
            raise ImageError(f"사진이 너무 큽니다 ({path.stat().st_size / 1e6:.1f}MB). {limit / 1e6:.0f}MB 이하로 줄여 주세요.")
        return path.read_bytes(), path.name
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), ""
    if hasattr(source, "read"):  # 업로드된 파일 객체 (Streamlit UploadedFile 등)
        stream: BinaryIO = source
        name = str(getattr(source, "name", "") or "")
        if hasattr(source, "getvalue"):  # 화면에서 미리보기로 이미 한 번 읽힌 뒤에도 전체를 얻는다
            return bytes(source.getvalue()), name
        try:
            stream.seek(0)
        except (AttributeError, OSError, ValueError):
            pass
        return stream.read(limit + 1), name
    raise ImageError(f"지원하지 않는 입력 형식입니다: {type(source).__name__}")


def load_image(source: Any, settings: Settings) -> PreparedImage:
    """경로·바이트·파일 객체·PIL 이미지를 받아 인식에 쓸 수 있는 형태로 만든다."""
    name, size_in = "", 0
    if isinstance(source, Image.Image):
        image = source
    else:
        limit = int(settings.max_image_mb * 1_000_000)
        data, name = _read_bytes(source, limit)
        size_in = len(data)
        if not data:
            raise ImageError("빈 파일입니다. 사진을 다시 올려 주세요.")
        if size_in > limit:
            raise ImageError(f"사진이 너무 큽니다. {settings.max_image_mb:g}MB 이하로 줄여 주세요.")
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
        except UnidentifiedImageError as exc:
            hint = "" if HEIC_SUPPORTED else " 아이폰의 HEIC 사진은 JPG 로 바꿔서 올려 주세요."
            raise ImageError("사진으로 읽을 수 없는 파일입니다. JPG·PNG 파일을 올려 주세요." + hint) from exc
        except Image.DecompressionBombError as exc:
            raise ImageError("사진의 해상도가 지나치게 큽니다. 더 작은 사진을 올려 주세요.") from exc
        except (OSError, ValueError, SyntaxError) as exc:
            raise ImageError("사진 파일이 손상됐습니다. 다시 찍거나 다른 파일을 올려 주세요.") from exc

    try:
        image = ImageOps.exif_transpose(image)  # 휴대폰 사진의 회전 정보 반영
    except Exception:  # EXIF 가 깨져 있어도 사진 자체는 쓸 수 있다
        pass
    if image.mode != "RGB":
        if image.mode in ("RGBA", "LA", "P"):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, "white")  # 투명 배경은 흰색으로
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        else:
            image = image.convert("RGB")

    original = image.size
    if min(original) < MIN_SIDE:
        raise ImageError(f"사진이 너무 작습니다 ({original[0]}×{original[1]}). 글자가 보이는 크기의 사진을 올려 주세요.")
    longest = max(original)
    if longest > settings.max_image_side:
        scale = settings.max_image_side / longest
        image = image.resize((max(1, round(original[0] * scale)), max(1, round(original[1] * scale))), Image.LANCZOS)
    return PreparedImage(image=image, original_size=original, name=name, bytes_in=size_in)
