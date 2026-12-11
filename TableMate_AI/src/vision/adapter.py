"""Adapter for the existing backend OCRProvider async bytes -> OCRResult contract."""
import asyncio
import base64
import io
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


class VisionUnavailable(RuntimeError):
    pass


def image_bytes(image):
    if image.startswith('data:image/'):
        header, encoded = image.split(',',1)
        if ';base64' not in header or len(encoded)>14*1024*1024:
            raise ValueError('invalid image data URL')
        payload = base64.b64decode(encoded,validate=True)
    else:
        path = Path(image)
        if path.stat().st_size>10*1024*1024:
            raise ValueError('image too large')
        payload = path.read_bytes()
    if not payload or len(payload)>10*1024*1024:
        raise ValueError('invalid image size')
    from PIL import Image
    with Image.open(io.BytesIO(payload)) as picture:
        if picture.format not in ('PNG','JPEG','WEBP') or picture.width*picture.height>25_000_000 or getattr(picture,'n_frames',1)!=1:
            raise ValueError('unsupported image')
        picture.verify()
    with Image.open(io.BytesIO(payload)) as picture:
        picture.load()
    return payload


def recognize(provider, image):
    if provider is None:
        raise VisionUnavailable('No OCR provider configured')
    data = image_bytes(image)
    result = provider.recognize_menu(data)
    if hasattr(result,'__await__'):
        async def await_result():
            return await result
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            result = asyncio.run(await_result())
        else:
            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(lambda: asyncio.run(await_result())).result()
    if hasattr(result,'model_dump'):
        result = result.model_dump(mode='json')
    if not isinstance(result,dict) or not isinstance(result.get('items'),list) or len(result['items'])>100:
        raise ValueError('invalid OCR result')
    if not getattr(provider, 'preserves_menuvision_payload', False):
        from .schemas import OCRResult
        result = OCRResult.model_validate(result).model_dump(mode='json')
    ids = set()
    for item in result['items']:
        if not isinstance(item,dict) or not isinstance(item.get('menu_name_ko'),str) or not item['menu_name_ko'].strip():
            raise ValueError('invalid OCR item')
        ident = item.get('id')
        if not isinstance(ident,str) or not ident or ident in ids:
            raise ValueError('missing or duplicate OCR item id')
        ids.add(ident)
    return result
