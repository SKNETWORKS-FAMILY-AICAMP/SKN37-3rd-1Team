"""Allergen evidence has three states. Missing labels never establish absence."""
import re
from src.langgraph_core.i18n import RESTR, t, restr_name
from src.graph.adapters import restriction_keys


def allergen_evidence(documents, key):
    words = RESTR[key][1]
    positives, negatives = [], []
    for doc in documents:
        text, meta = doc.get('text', ''), doc.get('metadata') or {}
        # Explicit absence is valid only if a source actually records it; these CSVs normally do not.
        explicit = key in meta.get('explicit_absent_allergens', []) and bool(meta.get('source_url'))
        if explicit:
            negatives.append(doc)
        elif any(word in text for word in words):
            positives.append(doc)
    if positives: return 'present', positives
    if negatives: return 'explicit_absent', negatives
    return 'unknown', []


def safety_answer(question, profile, docs, lang):
    keys, _ = restriction_keys(profile)
    allergy_question = bool(re.search(r'allerg|알레르|알러|アレル|过敏|過敏', question, re.I))
    if allergy_question:
        spans = []
        for k, (names, words, kind) in RESTR.items():
            if kind != 'allergy': continue
            for word in (*names, *words):
                for match in re.finditer(re.escape(word), question, re.I):
                    spans.append((match.start(), match.end(), k))
        keys += [k for a, b, k in spans if not any(c <= a and b <= d and d-c > b-a for c, d, _ in spans)]
    keys = list(dict.fromkeys(k for k in keys if k in RESTR and RESTR[k][2] == 'allergy'))
    if not keys: return None, []
    evidence = []
    lines = []
    for key in keys:
        status, sources = allergen_evidence(docs, key)
        evidence.append({'allergen': key, 'state': status, 'source_count': len(sources)})
        label = restr_name(key, lang)
        if status == 'present':
            hits = [w for w in RESTR[key][1] if any(w in d.get('text', '') for d in sources)]
            lines.append(t('restr_found', lang, x=label, w=', '.join(hits[:4])))
        elif status == 'explicit_absent':
            lines.append(f'{label}: explicit absence is recorded only for the cited source; this is not a restaurant safety guarantee.')
        else:
            lines.append(t('restr_unknown', lang, x=label))
    lines.append(t('reminder', lang))
    return '\n'.join(lines), evidence
