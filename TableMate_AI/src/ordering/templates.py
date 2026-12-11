"""Deterministic communication templates. Never submit orders or claim allergy removal."""

from .common import WARNINGS, Meta
from .schemas import OrderRequest, OrderResponse

# Order of translations throughout this module: Korean, English, Japanese, Chinese.
INDEX = {"ko": 0, "en": 1, "ja": 2, "zh": 3}
ALLERGENS = {
    "Peanuts": ("땅콩", "peanuts", "落花生", "花生"),
    "Milk": ("우유", "milk", "乳", "牛奶"),
    "Eggs": ("달걀", "eggs", "卵", "鸡蛋"),
    "Soy": ("대두", "soy", "大豆", "大豆"),
    "Wheat": ("밀", "wheat", "小麦", "小麦"),
    "Shellfish": ("갑각류 및 조개류", "crustaceans and mollusks", "甲殻類・貝類", "甲壳类及贝类"),
    "Fish": ("생선", "fish", "魚", "鱼"),
    "Tree Nuts": ("견과류", "tree nuts", "木の実", "树坚果"),
    "Sesame": ("참깨", "sesame", "ごま", "芝麻"),
}
DIETS = {
    "Vegetarian": (
        "채식 (고기 및 해산물 제외)",
        "vegetarian (no meat or seafood)",
        "菜食（肉・魚介なし）",
        "素食（不含肉及海鲜）",
    ),
    "Vegan": (
        "비건 (동물성 식재료 제외)",
        "vegan (no animal ingredients)",
        "ヴィーガン（動物性食材なし）",
        "纯素（不含动物性食材）",
    ),
    "No Pork": ("돼지고기 제외", "no pork", "豚肉なし", "不含猪肉"),
    "No Beef": ("소고기 제외", "no beef", "牛肉なし", "不含牛肉"),
    "Halal Preference": (
        "할랄 인증 및 돼지고기·알코올 사용 여부",
        "halal certification and pork/alcohol use",
        "ハラール認証・豚肉・アルコールの使用",
        "清真认证及猪肉、酒精使用情况",
    ),
}
SPICE = {
    "not_spicy": ("맵지 않게 해 주세요.", "Please make it not spicy.", "辛くしないでください。", "请不要放辣。"),
    "less_spicy": ("덜 맵게 해 주세요.", "Please make it less spicy.", "辛さを控えめにしてください。", "请少放辣。"),
}
PHRASES = [
    ("소스는 따로 주세요.", "Sauce on the side, please.", "ソースは別にしてください。", "请把酱料单独放。"),
    ("돼지고기는 빼 주세요.", "No pork, please.", "豚肉は抜いてください。", "请不要放猪肉。"),
    SPICE["not_spicy"],
    SPICE["less_spicy"],
]
ALIASES = {
    "sauce on the side": 0,
    "sauce separately": 0,
    "gochujang on the side": 0,
    "소스 따로": 0,
    "no pork": 1,
    "not spicy": 2,
    "less spicy": 3,
}
for phrase_id, translations in enumerate(PHRASES):
    for translation in translations:
        ALIASES[translation.casefold().rstrip(".。 ")] = phrase_id

NAMES = {
    "비빔밥": ("비빔밥", "Bibimbap", "ビビンバ", "拌饭"),
    "돌솥비빔밥": ("돌솥비빔밥", "Stone Pot Bibimbap", "石焼ビビンバ", "石锅拌饭"),
    "불고기": ("불고기", "Bulgogi", "プルコギ", "烤牛肉"),
    "김치찌개": ("김치찌개", "Kimchi Stew", "キムチチゲ", "泡菜汤"),
    "된장찌개": ("된장찌개", "Soybean Paste Stew", "テンジャンチゲ", "大酱汤"),
    "제육볶음": ("제육볶음", "Spicy Stir-fried Pork", "豚肉の辛炒め", "辣炒猪肉"),
    "삼겹살": ("삼겹살", "Grilled Pork Belly", "サムギョプサル", "烤五花肉"),
    "떡볶이": ("떡볶이", "Spicy Rice Cakes", "トッポッキ", "辣炒年糕"),
    "잡채": ("잡채", "Stir-fried Glass Noodles", "チャプチェ", "炒杂菜"),
    "해물파전": ("해물파전", "Seafood Pancake", "海鮮チヂミ", "海鲜葱饼"),
}


def generate_order(request: OrderRequest) -> OrderResponse:
    i = INDEX[request.language]
    untranslated = []
    ko = [", ".join(f"{x.menu_name_ko} {x.quantity}개" for x in request.items) + " 주세요."]
    labels = []
    for item in request.items:
        name = (
            item.menu_name_ko
            if i == 0
            else item.translated_name or NAMES.get(item.menu_name_ko, (item.menu_name_ko,) * 4)[i]
        )
        if i != 0 and not item.translated_name and item.menu_name_ko not in NAMES:
            untranslated.append(item.menu_name_ko)
        labels.append(f"{name} × {item.quantity}")
    translated = [("주문: ", "Please bring: ", "注文をお願いします：", "请给我：")[i] + ", ".join(labels)]

    def append_note(note: str, prefix_ko: str = "", prefix_local: str = ""):
        if not note:
            return
        phrase_id = ALIASES.get(note.casefold().rstrip(".。 "))
        if phrase_id is not None:
            ko.append(prefix_ko + PHRASES[phrase_id][0])
            translated.append(prefix_local + PHRASES[phrase_id][i])
        else:
            # Acknowledge unhandled requests, preserving the exact original instead of guessing.
            ko.append(prefix_ko + "추가 요청 (원문, 번역 확인 필요): " + note)
            translated.append(
                prefix_local
                + (
                    "추가 요청 원문: ",
                    "Original request (translation unverified): ",
                    "追加リクエスト原文（翻訳未確認）：",
                    "附加要求原文（翻译未确认）：",
                )[i]
                + note
            )
            untranslated.append(note)

    for item, label in zip(request.items, labels):
        append_note(item.note, item.menu_name_ko + ": ", label + ": ")
    append_note(request.note)
    if request.spice_preference != "default":
        ko.append(SPICE[request.spice_preference][0])
        translated.append(SPICE[request.spice_preference][i])
    if request.allergies:
        names_ko = ", ".join(ALLERGENS[x][0] for x in dict.fromkeys(request.allergies))
        names_local = ", ".join(ALLERGENS[x][i] for x in dict.fromkeys(request.allergies))
        ko.append(
            f"{names_ko} 알레르기가 있습니다. 해당 재료·기름과 교차 접촉 가능성을 확인해 주세요. 안전하게 준비할 수 없다면 알려 주세요."
        )
        translated.append(
            (
                f"{names_local} 알레르기가 있습니다. 재료·기름과 교차 접촉을 확인하고 안전한 준비가 어려우면 알려 주세요.",
                f"I am allergic to {names_local}. Check ingredients, oils and cross-contact. Tell me if safe preparation is not possible.",
                f"{names_local}のアレルギーがあります。材料・油・交差接触を確認し、安全に調理できなければ教えてください。",
                f"我对{names_local}过敏。请确认食材、用油及交叉接触；如无法安全制作，请告知。",
            )[i]
        )
    if request.dietary_preferences:
        names_ko = ", ".join(DIETS[x][0] for x in dict.fromkeys(request.dietary_preferences))
        names_local = ", ".join(DIETS[x][i] for x in dict.fromkeys(request.dietary_preferences))
        ko.append(f"식이 요청: {names_ko}. 재료와 조리 방법 및 대응 가능 여부를 확인해 주세요.")
        translated.append(
            (
                f"식이 요청: {names_local}. 재료, 조리법 및 대응 가능 여부를 확인해 주세요.",
                f"Dietary request: {names_local}. Please confirm ingredients, preparation and availability.",
                f"食事の要望：{names_local}。材料、調理法、対応の可否を確認してください。",
                f"饮食要求：{names_local}。请确认食材、烹饪方法及能否满足要求。 ",
            )[i]
        )
    return OrderResponse(
        korean_text="\n".join(ko),
        translated_text="\n".join(translated),
        language=request.language,
        untranslated_requests=list(dict.fromkeys(untranslated)),
        translation_complete=not untranslated,
        safety_notice=WARNINGS[request.language],
        meta=Meta(mode="template", is_mock=False, provider="order-template-v1"),
    )
