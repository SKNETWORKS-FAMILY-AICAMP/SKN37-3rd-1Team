"""menuvision — 메뉴판 사진을 읽어 메뉴 이름을 뽑고, 팀이 전처리한 메뉴 자료와 이어 주는 모듈.

    from menuvision import MenuVision
    vision = MenuVision.from_settings()
    result = vision.read("menu.jpg")
"""
from .catalog import Catalog
from .image import ImageError
from .pipeline import MenuVision
from .reader import ReaderError
from .schema import MenuEntry, MenuReadResult, ReadItem
from .settings import ConfigError, get_settings

__version__ = "0.5.5"
__all__ = [
    "Catalog", "ConfigError", "ImageError", "MenuEntry", "MenuReadResult", "MenuVision",
    "ReadItem", "ReaderError", "get_settings",
]  # fmt: skip
