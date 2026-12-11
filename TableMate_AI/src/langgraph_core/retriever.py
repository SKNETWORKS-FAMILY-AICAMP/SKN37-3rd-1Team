"""임시 검색기 (RAG 담당 함수가 나오면 graph.build_graph(retriever_fn=...) 로 교체).

인터페이스(RAG 담당과 합의 예정):
    retrieve(query, lang="ko", k=5, source=None) -> [{"text","score","source","metadata"}]
    - 결과가 없으면 [] (예외를 던지지 않는다)
    - score: 클수록 비슷함(0~1). 800선/AI Hub/레시피는 메뉴명 일치 기준으로 계산한다.
"""
from __future__ import annotations

import re

from . import data


def _doc(text: str, score: float, source: str, **meta) -> dict:
    return {"text": text, "score": round(score, 3), "source": source, "metadata": meta}


def retrieve(query: str, lang: str = "ko", k: int = 5, source: str | None = None, semantic=None) -> list[dict]:
    """semantic: 의미 검색 함수 semantic(query, lang, k, source) -> 문서 목록(RAG 담당 파이프라인). 없으면 이름 검색만 쓴다."""
    q = (query or "").strip()
    if not q:
        return []
    m = data.find(q)
    base = {"exact": 1.0, "similar": 0.8}.get(m.kind, 0.0)
    docs: list[dict] = []

    if m.menu800:
        r = m.menu800
        docs.append(_doc(f"{r[f'{lang}_name']}\n{r[f'{lang}_desc']}", base, "menu800",
                         menu_name=r["ko_name"], matched=m.kind, category=r["category"], roman=r["roman"]))
    if m.aihub:
        a = m.aihub
        same = data.norm(a["ko"]) == data.norm(q)
        if a["has_ingredients"]:
            text = f"{a['names'].get(lang, a['ko'])}\n메뉴판 라벨 기준 재료: {', '.join(a['ingredients'][lang] or a['ingredients']['ko'])}"
            if a["allergens"]:
                text += f"\n메뉴판 표기 알레르기: {', '.join(a['allergens'])}"
            if a["varies"]:
                text += "\n(같은 메뉴라도 식당마다 재료 표기가 다름)"
        else:
            text = f"{a['names'].get(lang, a['ko'])}\n재료 정보 없음"
        docs.append(_doc(text, 1.0 if same else max(base, 0.8), "aihub", menu_name=a["ko"],
                         matched="exact" if same else m.kind, has_ingredients=a["has_ingredients"]))
    if m.recipe and m.recipe["parts"]:
        same = data.norm(m.recipe["name"]) == data.norm(q)
        docs.append(_doc(f"{m.recipe['name']} (일반 레시피)\n재료: {m.recipe['parts']}", 1.0 if same else max(base, 0.8),
                         "recipe", menu_name=m.recipe["name"], matched="exact" if same else m.kind, has_ingredients=True))

    if not docs:  # 메뉴명 일치가 없을 때: 단어 겹침(임시 — 실제 RAG의 벡터 검색이 대신함). 낮은 점수만 부여.
        toks = [t for t in re.findall(r"[가-힣]{2,}|[A-Za-z]{4,}", q.lower())]
        if toks:
            for r in data.load_menu800().values():
                hay = f"{r['ko_name']} {r['ko_desc']} {r['en_name']} {r['en_desc']}".lower()
                hit = sum(t in hay for t in toks)
                if hit:
                    docs.append(_doc(f"{r[f'{lang}_name']}\n{r[f'{lang}_desc']}", 0.5 * hit / len(toks), "menu800",
                                     menu_name=r["ko_name"], matched="keyword", category=r["category"]))
    if semantic is not None:   # 메뉴 이름이 정확히 일치하면 데이터가 이미 있으므로 비싼 의미 검색은 건너뛴다
        semantic_docs = semantic(q, lang, k, source) or []
        replaced = {(d['source'], data.norm(d['metadata']['menu_name'])) for d in semantic_docs}
        docs = [d for d in docs if (d['source'], data.norm(d['metadata'].get('menu_name', ''))) not in replaced]
        docs.extend(semantic_docs)
        seen, unique = set(), []
        for d in docs:
            ident = d['metadata'].get('chunk_id') or (d['source'], d['text'])
            if ident not in seen:
                seen.add(ident); unique.append(d)
        docs = unique
    if source:
        docs = [d for d in docs if d["source"] == source]
    return sorted(docs, key=lambda d: -d["score"])[:k]
