"""Lossless MenuVision -> backend OCRProvider / SPA conversion."""
from menuvision.handoff import entry_payload
from menuvision.schema import CONFIRMED_RELATIONS


def graph_item(row, index, catalog):
    """Only confirmed top matches or explicit UI picks may become retrieval scope."""
    raw = row.get('text') or row.get('ko') or ''
    parts = row.get('parts') or []
    names = []
    for part in parts:
        candidates = part.get('candidates', [])
        pick = part.get('pick')
        explicit = isinstance(pick, int) and not isinstance(pick, bool) and 0 <= pick < len(candidates)
        candidate = candidates[pick] if explicit else (candidates[0] if candidates else {})
        trusted = explicit or (not row.get('unclear') and candidate.get('relation') in CONFIRMED_RELATIONS)
        name = candidate.get('name_ko', '')
        known = catalog.get(name)
        if not trusted or not known:
            break
        names.append(known.name_ko)
    confirmed = bool(parts) and len(names) == len(parts)
    # Old clients have no candidate objects. Re-match board text, never trust `dishes` alone.
    if not parts and not row.get('status') and not row.get('unclear'):
        known = catalog.get(raw)
        if known:
            names, confirmed = [known.name_ko], True
    status = 'matched' if confirmed else ('check' if parts and any(p.get('candidates') for p in parts) else 'unknown')
    return {**row, 'id': str(row.get('id') or f'menu_{index}'), 'board_text': raw,
            'menu_name_ko': names[0] if confirmed and len(names) == 1 else raw,
            'standard_names': names if confirmed else [], 'status': status,
            'user_confirmed': confirmed and any(p.get('pick') is not None for p in parts),
            'price_krw': row.get('price'), 'confidence': row.get('confidence'),
            'rag_eligible': confirmed and len(names) == 1}


class MenuVisionOCRProvider:
    preserves_menuvision_payload = True

    def __init__(self, vision):
        self.vision = vision

    async def recognize_menu(self, image_bytes):
        result = self.vision.read(image_bytes)
        return {'items': [graph_item(entry_payload(e), i, self.vision.catalog) for i, e in enumerate(result.entries)],
                'warnings': result.warnings}
