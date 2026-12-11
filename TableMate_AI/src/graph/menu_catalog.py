"""Name-only catalog. Adapted from core.graph's longest-alias matching.

No ingredient/recipe retrieval is performed here; RAG owns factual documents.
"""
import csv
import re
from functools import lru_cache
from pathlib import Path

from rag.loader import MENU800_PATH, AIHUB_PATH, RECIPE_PATH


def norm(text):
    return re.sub(r'[\s()\[\]·\-_,.+/~!?:：]', '', str(text or '')).casefold()


@lru_cache(maxsize=1)
def _aliases(version):
    aliases = {}
    specs = [(MENU800_PATH, 'ko_name', ['ko_name','roman','en_name','ja_name','zh_s_name','zh_t_name']),
             (AIHUB_PATH, 'food_name_ko', ['food_name_ko','food_name_roman','food_name_en','food_name_ja','food_name_zh_cn','food_name_zh_tw']),
             (RECIPE_PATH, 'RCP_NM', ['RCP_NM'])]
    for path, key, fields in specs:
        if not path.exists():
            continue
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                ko = row.get(key, '').strip()
                if ko:
                    for field in fields:
                        alias = row.get(field, '').strip().strip('.')
                        if alias and alias.casefold() not in ('unknown','nan','none'):
                            aliases.setdefault(alias.casefold(), ko)
    return aliases


def _version():
    paths = [MENU800_PATH, AIHUB_PATH, RECIPE_PATH]
    version = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else (str(p),0,0) for p in paths)
    return version


def aliases():
    return _aliases(_version())


def canonical(name):
    return aliases().get(str(name).casefold().strip()) or next(
        (ko for alias, ko in aliases().items() if norm(alias) == norm(name)), str(name).strip())


@lru_cache(maxsize=1)
def _patterns(version):
    compiled = []
    for alias, ko in sorted(_aliases(version).items(), key=lambda item: len(item[0]), reverse=True):
        pattern = r'\s*'.join(re.escape(c) for c in alias if not c.isspace())
        if re.search('[a-z]', alias):
            pattern = r'(?<![a-z])' + pattern + r'(?![a-z])'
        compiled.append((re.compile(pattern), ko))
    return compiled


def find_dishes(question, n=2):
    text, found = question.casefold(), []
    # Longest alias wins; spacing in romanized names is optional.
    for pattern, ko in _patterns(_version()):
        match = pattern.search(text)
        if match:
            if ko not in found:
                found.append(ko)
            text = text[:match.start()] + ' ' * len(match[0]) + text[match.end():]
        if len(found) >= n:
            break
    return found
