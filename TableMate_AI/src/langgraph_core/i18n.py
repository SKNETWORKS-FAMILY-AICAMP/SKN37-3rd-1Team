"""화면 문구와 주문 문장 템플릿 (ko, en, ja, zh_s, zh_t).

주문 문장은 LLM이 아니라 템플릿으로 만든다 -> 같은 입력엔 항상 같은 문장, 환각 없음.
"""

LANGS = ("ko", "en", "ja", "zh_s", "zh_t")
LANG_LABEL = {"ko": "한국어", "en": "English", "ja": "日本語", "zh_s": "中文(简体)", "zh_t": "中文(繁體)"}

# key: (ko, en, ja, zh_s, zh_t)
UI = {
    "tagline": ("메뉴를 이해하고 자신 있게 주문하세요", "Understand your Korean menu and order with confidence",
                "韓国のメニューを理解して注文しよう", "看懂韩国菜单，轻松点餐", "看懂韓國菜單，輕鬆點餐"),
    "nav_scan": ("메뉴판", "Scan", "スキャン", "扫描", "掃描"),
    "nav_menu": ("메뉴", "Menu", "メニュー", "菜单", "菜單"),
    "nav_order": ("주문", "Order", "注文", "点餐", "點餐"),
    "nav_ask": ("질문", "Ask AI", "AIに質問", "问AI", "問AI"),
    "nav_settings": ("설정", "Settings", "設定", "设置", "設定"),
    "hero_title": ("메뉴판을 찍어 보세요", "Snap a menu", "メニューを撮影", "拍下菜单", "拍下菜單"),
    "hero_desc": ("사진 속 메뉴를 읽어 설명, 재료, 주문 문장을 알려 드려요.",
                  "We read the dishes and show descriptions, ingredients and a ready-to-use Korean order.",
                  "写真のメニューを読み取り、説明・材料・注文文を表示します。",
                  "识别照片中的菜品，提供说明、食材和韩语点餐用语。",
                  "辨識照片中的菜品，提供說明、食材和韓語點餐用語。"),
    "upload": ("메뉴판 사진 올리기", "Upload a menu photo", "メニュー写真をアップロード", "上传菜单照片", "上傳菜單照片"),
    "camera": ("카메라로 촬영", "Take a photo", "カメラで撮影", "拍照", "拍照"),
    "analyze": ("메뉴 분석하기", "Analyze menu", "メニューを分析", "分析菜单", "分析菜單"),
    "sample": ("샘플 메뉴로 체험", "Try a sample menu", "サンプルで試す", "体验示例菜单", "體驗示例菜單"),
    "ocr_on": ("OCR 연결됨", "OCR connected", "OCR接続済み", "OCR已连接", "OCR已連接"),
    "ocr_off": ("OCR 미연결 (.env에 API 키가 없어 샘플 메뉴만 사용 가능)",
                "OCR not connected (no API key in .env — sample menu only)",
                "OCR未接続(.envにAPIキーなし・サンプルのみ)", "OCR未连接（.env中没有API密钥，仅可用示例）",
                "OCR未連接（.env中沒有API金鑰，僅可用示例）"),
    "analyzing": ("메뉴를 읽는 중...", "Reading your menu...", "メニューを読み取り中...", "正在识别菜单...", "正在辨識菜單..."),
    "found_n": ("{n}개 메뉴를 찾았어요", "{n} dishes found", "{n}品見つかりました", "找到{n}道菜", "找到{n}道菜"),
    "edit_ocr": ("인식 결과 확인·수정 (이름/가격)", "Check recognized names & prices",
                 "認識結果を確認・修正", "检查/修改识别结果", "檢查/修改辨識結果"),
    "apply": ("수정 반영", "Apply changes", "反映", "应用修改", "套用修改"),
    "search": ("메뉴 검색", "Search dishes", "メニュー検索", "搜索菜品", "搜尋菜品"),
    "details": ("자세히", "Details", "詳細", "详情", "詳情"),
    "add": ("주문에 담기", "Add to order", "注文に追加", "加入点餐", "加入點餐"),
    "added": ("주문에 담았어요", "Added to order", "追加しました", "已加入", "已加入"),
    "no_menu": ("아직 메뉴가 없어요. '메뉴판' 탭에서 사진을 올려 주세요.",
                "No menu yet. Upload a photo in the Scan tab.", "メニューがありません。スキャンタブで写真を追加してください。",
                "还没有菜单，请在扫描页上传照片。", "還沒有菜單，請在掃描頁上傳照片。"),
    "tab_desc": ("설명", "About", "説明", "说明", "說明"),
    "tab_ing": ("재료 확인", "Ingredients", "材料", "食材", "食材"),
    "m_exact": ("데이터에서 찾음", "Found in database", "データベースで確認", "数据库中找到", "資料庫中找到"),
    "m_similar": ("비슷한 메뉴 '{x}' 기준", "Based on similar dish '{x}'", "類似メニュー「{x}」に基づく",
                  "基于相似菜品“{x}”", "基於相似菜品「{x}」"),
    "m_none": ("데이터에 없음", "Not in database", "データなし", "数据库中没有", "資料庫中沒有"),
    "no_desc": ("이 메뉴의 설명 데이터가 없습니다. 식당 직원에게 물어보세요.",
                "No description data for this dish. Please ask the staff.", "この料理の説明データはありません。店員にお尋ねください。",
                "没有该菜品的说明数据，请询问店员。", "沒有該菜品的說明資料，請詢問店員。"),
    "src_desc": ("출처: 한식진흥원 '한식메뉴 외국어표기 길라잡이 800선'", "Source: Korean Food Promotion Institute (800 dishes guide)",
                 "出典：韓食振興院「韓食メニュー外国語表記ガイド800選」", "来源：韩食振兴院《韩食菜单外语标记指南800选》",
                 "來源：韓食振興院《韓食菜單外語標記指南800選》"),
    "ing_label": ("메뉴판 라벨 기준 재료 (식당마다 다를 수 있어요)", "Ingredients on real menu labels (may vary by restaurant)",
                  "実際のメニュー表記の材料（店により異なります）", "菜单标签上的食材（各店可能不同）", "菜單標籤上的食材（各店可能不同）"),
    "allergen_label": ("메뉴판에 표기된 알레르기 재료", "Allergens noted on menu labels", "メニュー表記のアレルゲン",
                       "菜单标注的过敏原", "菜單標註的過敏原"),
    "variation": ("같은 메뉴라도 식당마다 재료 표기가 다릅니다.", "The same dish is listed with different ingredients across restaurants.",
                  "同じ料理でも店によって材料表記が異なります。", "同一道菜在不同餐厅标注的食材不同。", "同一道菜在不同餐廳標註的食材不同。"),
    "recipe_label": ("참고용 일반 레시피 재료 (실제 식당과 다를 수 있어요)", "Reference recipe ingredients (a general recipe; may differ)",
                     "参考レシピの材料（実際の店とは異なる場合あり）", "参考食谱食材（可能与实际餐厅不同）", "參考食譜食材（可能與實際餐廳不同）"),
    "ing_none": ("재료 정보가 없습니다 — 확인할 수 없어요. 식당에 직접 물어보세요.",
                 "No ingredient information — cannot verify. Please ask the restaurant.", "材料情報がありません。確認できません。店に直接お尋ねください。",
                 "没有食材信息，无法确认，请直接询问餐厅。", "沒有食材資訊，無法確認，請直接詢問餐廳。"),
    "restr_head": ("내 알레르기·식이 제한 확인", "Checking my allergies / diet", "アレルギー・食事制限の確認",
                   "检查我的过敏与饮食限制", "檢查我的過敏與飲食限制"),
    "restr_found": ("⚠️ {x}: 관련 재료가 보여요 ({w})", "⚠️ {x}: related ingredient found ({w})", "⚠️ {x}：関連する材料があります（{w}）",
                    "⚠️ {x}：发现相关食材（{w}）", "⚠️ {x}：發現相關食材（{w}）"),
    "restr_none": ("{x}: 확인된 정보에는 없음 (안전을 보장하지 않아요)", "{x}: not found in the available info (not a guarantee)",
                   "{x}：確認できた情報にはなし（安全の保証ではありません）", "{x}：现有信息中未发现（不代表安全）", "{x}：現有資訊中未發現（不代表安全）"),
    "restr_unknown": ("❔ {x}: 재료 정보가 없어 확인할 수 없어요", "❔ {x}: no ingredient info — cannot verify", "❔ {x}：材料情報がなく確認できません",
                      "❔ {x}：没有食材信息，无法确认", "❔ {x}：沒有食材資訊，無法確認"),
    "reminder": ("재료와 조리 방법은 식당마다 다를 수 있습니다. 주문 전에 직원에게 꼭 확인하세요.",
                 "Ingredients and preparation vary by restaurant. Please confirm with the staff before ordering.",
                 "材料や調理法は店により異なります。注文前に必ず店員に確認してください。",
                 "食材和做法因餐厅而异，点餐前请务必向店员确认。", "食材和做法因餐廳而異，點餐前請務必向店員確認。"),
    "order_title": ("주문 도우미", "Order helper", "注文サポート", "点餐助手", "點餐助手"),
    "order_empty": ("담은 메뉴가 없어요.", "Your order is empty.", "注文リストが空です。", "还没有选择菜品。", "還沒有選擇菜品。"),
    "qty": ("수량", "Qty", "数量", "数量", "數量"),
    "item_note": ("메뉴별 요청", "Request for this dish", "この料理へのリクエスト", "对该菜的要求", "對該菜的要求"),
    "std_req": ("자주 쓰는 요청", "Common requests", "よくあるリクエスト", "常用要求", "常用要求"),
    "ko_text": ("직원에게 보여 줄 한국어 주문", "Korean order to show the staff", "店員に見せる韓国語の注文",
                "给店员看的韩语点餐", "給店員看的韓語點餐"),
    "tr_text": ("내 언어로 보기", "In my language", "自分の言語で", "我的语言", "我的語言"),
    "staff_mode": ("직원에게 크게 보여주기", "Show to staff (large)", "店員に大きく表示", "放大给店员看", "放大給店員看"),
    "total": ("예상 합계", "Estimated total", "合計目安", "预计合计", "預計合計"),
    "price_unknown": ("가격을 모르는 메뉴는 합계에서 빠졌어요.", "Dishes with unknown prices are not included.",
                      "価格不明の料理は合計に含まれません。", "价格未知的菜品未计入合计。", "價格未知的菜品未計入合計。"),
    "clear": ("비우기", "Clear", "クリア", "清空", "清空"),
    "free_text_note": ("직접 입력한 요청은 번역되지 않고 그대로 들어갑니다.", "Free-text requests are not translated.",
                       "自由入力のリクエストは翻訳されません。", "自由输入的要求不会被翻译。", "自由輸入的要求不會被翻譯。"),
    "comm_only": ("이 화면은 의사소통 보조용이며 주문이 식당에 전송되지 않습니다.", "This is a communication aid; nothing is sent to the restaurant.",
                  "これはコミュニケーション補助です。注文は送信されません。", "此页面仅为沟通辅助，不会向餐厅发送订单。", "此頁面僅為溝通輔助，不會向餐廳發送訂單。"),
    "language": ("언어", "Language", "言語", "语言", "語言"),
    "restrictions": ("알레르기 · 식이 제한", "Allergies & dietary restrictions", "アレルギー・食事制限", "过敏与饮食限制", "過敏與飲食限制"),
    "restr_help": ("선택하면 메뉴 재료 확인과 주문 문장에 반영돼요. 참고용이며 안전을 보장하지 않습니다.",
                   "Used for ingredient checks and your order text. For reference only — not a safety guarantee.",
                   "材料確認と注文文に反映されます。参考情報であり安全を保証しません。",
                   "将用于食材检查和点餐用语，仅供参考，不保证安全。", "將用於食材檢查和點餐用語，僅供參考，不保證安全。"),
    "ask_stub": ("LangGraph RAG 연결 예정 — 지금은 미연결 상태입니다.", "LangGraph RAG coming soon — not connected yet.",
                 "LangGraph RAG は接続予定です（現在未接続）。", "LangGraph RAG 即将接入（当前未连接）。", "LangGraph RAG 即將接入（目前未連接）。"),
    "no_data": ("제공된 데이터에서 확인할 수 없습니다. 식당 직원에게 직접 물어보세요.",
                "I can't confirm that from the available data. Please ask the restaurant staff.",
                "提供されたデータでは確認できません。店員に直接お尋ねください。",
                "现有数据中无法确认，请直接询问餐厅店员。", "現有資料中無法確認，請直接詢問餐廳店員。"),
    "out_of_scope": ("이 서비스는 메뉴 설명, 재료 확인, 주문 도우미만 지원해요. (지도 검색·맞춤 추천은 지원하지 않습니다)",
                     "This service covers menu descriptions, ingredient checks and ordering help only (no map search or personalized recommendations).",
                     "このサービスはメニュー説明・材料確認・注文サポートのみ対応です（地図検索・おすすめは非対応）。",
                     "本服务仅支持菜品说明、食材确认和点餐辅助（不支持地图搜索和个性化推荐）。",
                     "本服務僅支援菜品說明、食材確認和點餐輔助（不支援地圖搜尋和個人化推薦）。"),
    "need_dish": ("어떤 메뉴인지 알려 주세요. 예: '불고기 2개 주문하고 싶어요'",
                  "Which dish do you mean? e.g. \"I'd like to order 2 bulgogi\"", "どの料理ですか？例：「プルコギを2つ注文したい」",
                  "请告诉我是哪道菜，例如“我想点2份烤牛肉”。", "請告訴我是哪道菜，例如「我想點2份烤牛肉」。"),
    "need_two": ("비교할 메뉴 두 개를 알려 주세요. 예: '김치찌개와 된장찌개 차이가 뭐예요?'",
                 "Please name two dishes to compare. e.g. \"What is the difference between kimchi stew and soybean paste stew?\"",
                 "比較するメニューを2つ教えてください。例：「キムチチゲとテンジャンチゲの違いは？」",
                 "请告诉我要比较的两道菜。例如：“泡菜汤和大酱汤有什么区别？”",
                 "請告訴我要比較的兩道菜。例如：「泡菜湯和大醬湯有什麼區別？」"),
    "need_menu": ("먼저 메뉴판을 스캔하거나 메뉴 이름을 알려 주세요. 예: '김치찌개 매워요?'",
                  "Please scan a menu or name a dish first. e.g. \"Is kimchi stew spicy?\"",
                  "先にメニューをスキャンするか、料理名を教えてください。例：「キムチチゲは辛い？」",
                  "请先扫描菜单或告诉我菜名。例如：“泡菜汤辣吗？”", "請先掃描菜單或告訴我菜名。例如：「泡菜湯辣嗎？」"),
    "spice_found": ("🌶️ 맵기: 데이터에 '{w}' 관련 표현이 있어 매울 수 있어요.", "🌶️ Spice: the data mentions '{w}', so it may be spicy.",
                    "🌶️ 辛さ：データに「{w}」の記載があり、辛い可能性があります。", "🌶️ 辣度：数据中提到“{w}”，可能会辣。", "🌶️ 辣度：資料中提到「{w}」，可能會辣。"),
    "spice_level": ("🌶️ 맵기: 메뉴판 라벨 기준 {n}단계(1~3)입니다. 식당마다 다를 수 있어요.", "🌶️ Spice: level {n} of 3 on the menu label. It may vary by restaurant.",
                    "🌶️ 辛さ：メニューのラベルでは{n}段階（1〜3）です。店により異なります。", "🌶️ 辣度：菜单标签为{n}级（1~3），各店可能不同。", "🌶️ 辣度：菜單標籤為{n}級（1~3），各店可能不同。"),
    "spice_unknown": ("🌶️ 맵기: 데이터에서 맵기 정보를 확인할 수 없습니다. '언급 없음'은 안 맵다는 뜻이 아니니 직원에게 확인해 주세요.",
                      "🌶️ Spice: the data has no spice information. No mention does not mean it is not spicy, so please ask the staff.",
                      "🌶️ 辛さ：データに辛さの情報がありません。記載がないことは辛くない意味ではないので、店員に確認してください。",
                      "🌶️ 辣度：数据中没有辣度信息。没有记载不代表不辣，请向店员确认。", "🌶️ 辣度：資料中沒有辣度資訊。沒有記載不代表不辣，請向店員確認。"),
    "spice_head": ("현재 메뉴판 메뉴의 맵기 정보입니다(데이터 기준).", "Spice information for the menu items (from the data).",
                   "現在のメニューの辛さ情報です（データ基準）。", "当前菜单的辣度信息（以数据为准）。", "目前菜單的辣度資訊（以資料為準）。"),
    "spice_li_found": ("⚠️ 매울 수 있음: {x}", "⚠️ May be spicy: {x}", "⚠️ 辛い可能性：{x}", "⚠️ 可能会辣：{x}", "⚠️ 可能會辣：{x}"),
    "spice_li_unknown": ("ℹ️ 맵기 정보 없음(직원에게 확인): {x}", "ℹ️ No spice info (ask the staff): {x}", "ℹ️ 辛さ情報なし（店員に確認）：{x}",
                         "ℹ️ 无辣度信息（请询问店员）：{x}", "ℹ️ 無辣度資訊（請詢問店員）：{x}"),
    "recipe_note": ("※ 이 서비스의 데이터에는 재료 정보만 있고 조리 순서(만드는 법)는 없습니다.",
                    "※ The data only lists ingredients; it has no cooking steps.",
                    "※ データには材料の情報のみで、調理手順はありません。",
                    "※ 数据中只有食材信息，没有烹饪步骤。",
                    "※ 資料中只有食材資訊，沒有烹飪步驟。"),
    "howto_note": ("※ 데이터에는 먹는 방법 안내가 없습니다. 위 설명을 참고하고, 먹는 법은 직원에게 물어보세요.",
                   "※ The data has no eating instructions. Please use the description above and ask the staff how to eat it.",
                   "※ データに食べ方の案内はありません。上の説明を参考に、食べ方は店員に聞いてください。",
                   "※ 数据中没有吃法说明。请参考上面的介绍，并向店员询问吃法。", "※ 資料中沒有吃法說明。請參考上面的介紹，並向店員詢問吃法。"),
    "empty_q": ("질문을 입력해 주세요.", "Please enter a question.", "質問を入力してください。", "请输入问题。", "請輸入問題。"),
    "llm_off_note": ("(LLM 미연결: 데이터 원문을 그대로 보여 드려요)", "(LLM not connected: showing the source data as-is)",
                     "（LLM未接続：データ原文を表示しています）", "（LLM未连接：直接显示数据原文）", "（LLM未連接：直接顯示資料原文）"),
    "similar_note": ("※ 비슷한 메뉴 '{x}'의 정보를 기준으로 한 답변입니다.", "※ Based on the similar dish '{x}'.",
                     "※ 類似メニュー「{x}」の情報に基づく回答です。", "※ 本回答基于相似菜品“{x}”的信息。", "※ 本回答基於相似菜品「{x}」的資訊。"),
    "which_dish": ("어떤 메뉴를 말씀하시는지 알려 주세요. 메뉴판에서 메뉴를 고르거나 이름을 적어 주세요.", "Which dish do you mean? Please pick a dish from the menu or type its name.",
                   "どのメニューのことですか？メニューから選ぶか、名前を入力してください。", "请问是哪道菜？请从菜单中选择或输入菜名。", "請問是哪道菜？請從菜單中選擇或輸入菜名。"),
    "name_head": ("'{x}'의 이름 표기:", "Names for '{x}':", "「{x}」の表記:", "“{x}”的名称：", "「{x}」的名稱："),
    "unsupported": ("칼로리·가격·할랄/코셔 인증 정보는 이 서비스의 데이터에 없습니다. 식당에 직접 확인해 주세요.", "Calorie, price and halal/kosher information is not in this service's data. Please ask the restaurant.",
                    "カロリー・価格・ハラール/コーシャ認証の情報はこのサービスのデータにありません。お店に直接ご確認ください。", "本服务的数据中没有热量、价格及清真/犹太认证信息，请直接询问餐厅。", "本服務的資料中沒有熱量、價格及清真/猶太認證資訊，請直接詢問餐廳。"),
    "excl_list": ("조건에 맞는 메뉴: {x}", "Matching dishes: {x}", "条件に合うメニュー: {x}", "符合条件的菜品：{x}", "符合條件的菜品：{x}"),
    "excl_note": ("※ 재료 목록으로 '{x}' 없음이 확인된 메뉴만 보여 드립니다. 재료 정보가 없는 메뉴는 제외했습니다.", "※ Only dishes whose ingredient list confirms no {x} are shown. Dishes without ingredient data were left out.",
                  "※ 食材リストで「{x}」なしと確認できたメニューのみ表示しています。食材情報のないメニューは除外しました。", "※ 仅显示食材清单中确认不含“{x}”的菜品，缺少食材信息的菜品已排除。", "※ 僅顯示食材清單中確認不含「{x}」的菜品，缺少食材資訊的菜品已排除。"),
    "ask_ph": ("음식에 대해 물어보세요", "Ask about Korean food", "韓国料理について質問", "询问韩国料理", "詢問韓國料理"),
}


def t(key: str, lang: str, **kw) -> str:
    s = UI[key][LANGS.index(lang)]
    return s.format(**kw) if kw else s


# ---- 주문 문장 템플릿 --------------------------------------------------
ITEM_FMT = {
    "ko": "{name} {qty}개 주세요.", "en": "{name} ×{qty}, please.", "ja": "{name}を{qty}つお願いします。",
    "zh_s": "请来{qty}份{name}。", "zh_t": "請來{qty}份{name}。",
}
ALLERGY_FMT = {
    "ko": "{x} 알레르기가 있습니다. 들어가 있나요?", "en": "I'm allergic to {x}. Does this contain it?",
    "ja": "{x}アレルギーがあります。入っていますか？", "zh_s": "我对{x}过敏。里面有吗？", "zh_t": "我對{x}過敏。裡面有嗎？",
}
DIET_FMT = {
    "ko": "{x} 들어간 음식은 먹지 않습니다. 들어가 있나요?", "en": "I don't eat {x}. Does this contain it?",
    "ja": "{x}は食べません。入っていますか？", "zh_s": "我不吃{x}。里面有吗？", "zh_t": "我不吃{x}。裡面有嗎？",
}

# key: (ko, en, ja, zh_s, zh_t)
REQUESTS = {
    "less_spicy": ("덜 맵게 해 주세요.", "Less spicy, please.", "辛さ控えめでお願いします。", "请少放辣。", "請少放辣。"),
    "not_spicy": ("맵지 않게 해 주세요.", "Not spicy, please.", "辛くしないでください。", "请不要放辣。", "請不要放辣。"),
    "takeout": ("포장해 주세요.", "To go, please.", "持ち帰りでお願いします。", "请打包。", "請打包。"),
    "water": ("물 좀 주세요.", "Water, please.", "お水をください。", "请给我水。", "請給我水。"),
    "side": ("반찬 좀 더 주세요.", "More side dishes, please.", "おかずをもう少しください。", "请再加点小菜。", "請再加點小菜。"),
    "bill": ("계산해 주세요.", "Check, please.", "お会計をお願いします。", "请结账。", "請結帳。"),
    "no_cilantro": ("고수는 빼 주세요.", "No cilantro, please.", "パクチーは抜いてください。", "请不要放香菜。", "請不要放香菜。"),
    "plate": ("앞접시 주세요.", "Small plates, please.", "取り皿をください。", "请给我小碟。", "請給我小碟。"),
}

# 알레르기 / 식이 제한: (이름 5개국어), 한국어 키워드, 종류
RESTR = {
    "peanut": (("땅콩", "peanuts", "ピーナッツ", "花生", "花生"), ["땅콩"], "allergy"),
    "milk": (("우유", "milk", "乳製品", "牛奶", "牛奶"), ["우유", "치즈", "버터", "생크림", "요구르트", "크림"], "allergy"),
    "egg": (("달걀", "eggs", "卵", "鸡蛋", "雞蛋"), ["달걀", "계란", "메추리알", "지단"], "allergy"),
    "soy": (("대두", "soy", "大豆", "大豆", "大豆"), ["대두", "두부", "콩", "된장", "간장", "두유", "청국장"], "allergy"),
    "wheat": (("밀", "wheat", "小麦", "小麦", "小麥"), ["밀가루", "국수", "수제비", "칼국수", "빵", "만두", "라면"], "allergy"),
    "shellfish": (("갑각류·조개류", "shellfish", "甲殻類・貝類", "甲壳类和贝类", "甲殼類和貝類"),
                  ["새우", "꽃게", "대게", "게장", "게살", "랍스터", "가재", "조개", "굴", "전복", "홍합", "바지락"], "allergy"),
    "fish": (("생선", "fish", "魚", "鱼", "魚"), ["생선", "멸치", "황태", "명태", "고등어", "조기", "갈치", "참치", "어묵", "액젓"], "allergy"),
    "sesame": (("참깨", "sesame", "ごま", "芝麻", "芝麻"), ["참깨", "참기름", "깨소금", "통깨", "들깨", "들기름"], "allergy"),
    "treenut": (("견과류", "tree nuts", "ナッツ類", "坚果", "堅果"), ["호두", "잣", "아몬드", "캐슈", "밤"], "allergy"),
    "pork": (("돼지고기", "pork", "豚肉", "猪肉", "豬肉"), ["돼지", "삼겹", "베이컨", "햄", "족발", "순대", "제육", "보쌈"], "diet"),
    "beef": (("소고기", "beef", "牛肉", "牛肉", "牛肉"), ["소고기", "쇠고기", "우둔", "차돌", "갈비", "사골", "곱창", "육회", "양지"], "diet"),
    "vegetarian": (("고기·해산물", "meat and seafood", "肉と魚介類", "肉类和海鲜", "肉類和海鮮"),
                   ["돼지", "삼겹", "소고기", "쇠고기", "닭", "갈비", "햄", "베이컨", "생선", "새우", "오징어", "낙지", "조개", "멸치", "황태", "육수", "어묵"], "diet"),
}


def restr_name(key: str, lang: str) -> str:
    return RESTR[key][0][LANGS.index(lang)]


def _lang_i(lang: str) -> int:
    return LANGS.index(lang)


def request_text(key: str, lang: str) -> str:
    return REQUESTS[key][_lang_i(lang)]


def build_order(items: list[dict], lang: str, restrictions: list[str], order_requests: list[str]) -> tuple[str, str]:
    """items: [{ko, name(내 언어 표기), qty, note}] -> (한국어 문장, 내 언어 문장)."""
    ko_lines, tr_lines = [], []
    for it in items:
        ko_lines.append(ITEM_FMT["ko"].format(name=it["ko"], qty=it["qty"]))
        tr_lines.append(ITEM_FMT[lang].format(name=it["name"], qty=it["qty"]))
        note = (it.get("note") or "").strip()
        if note:
            ko_lines.append(f"  · {it['ko']}: {note}")
            tr_lines.append(f"  · {it['name']}: {note}")
    for r in order_requests:
        ko_lines.append(REQUESTS[r][0])
        tr_lines.append(request_text(r, lang))
    for r in restrictions:
        names, _, kind = RESTR[r]
        fmt = ALLERGY_FMT if kind == "allergy" else DIET_FMT
        ko_lines.append(fmt["ko"].format(x=names[0]))
        tr_lines.append(fmt[lang].format(x=names[_lang_i(lang)]))
    return "\n".join(ko_lines), "\n".join(tr_lines)

RESTR.update({
 'buckwheat': (("메밀", "buckwheat", "そば", "荞麦", "蕎麥"), ["메밀", "모밀"], "allergy"),
 'vegan': (("동물성 식재료", "animal ingredients", "動物性食材", "动物性食材", "動物性食材"), RESTR['vegetarian'][1] + ["우유", "버터", "치즈", "달걀", "계란", "꿀"], "diet"),
 'halal': (("할랄 인증", "halal certification", "ハラール認証", "清真认证", "清真認證"), ["돼지", "술", "알코올"], "diet"),
})

# 탐색형 질문(조건에 맞는 요리 목록)·되묻기 문구
UI.update({
    "find_head": ("조건({x})에 맞는 메뉴예요:", "Dishes that match ({x}):", "条件（{x}）に合うメニュー:", "符合条件（{x}）的菜品：", "符合條件（{x}）的菜品："),
    "find_not_in_scan": ("※ 스캔한 메뉴판에는 조건에 맞는 메뉴가 없어서, 일반적인 한식에서 골랐어요.",
                         "※ Nothing on the scanned menu matched, so these are common Korean dishes in general.",
                         "※ スキャンしたメニューには該当がなかったため、一般的な韓国料理から選びました。",
                         "※ 扫描的菜单中没有符合条件的菜品，以下为一般韩国菜。",
                         "※ 掃描的菜單中沒有符合條件的菜品，以下為一般韓國菜。"),
    "find_without_note": ("※ 재료 목록에서 해당 재료가 보이지 않는 메뉴만 골랐어요. 식당마다 다를 수 있으니 직원에게 확인하세요.",
                          "※ Only dishes whose ingredient lists show none of those ingredients. Recipes vary, so please confirm with the staff.",
                          "※ 材料リストに該当材料が見当たらない料理だけを選びました。店によって異なるので店員に確認してください。",
                          "※ 只选了食材清单中没有该食材的菜品。各店做法不同，请向店员确认。",
                          "※ 只選了食材清單中沒有該食材的菜品。各店做法不同，請向店員確認。"),
    "typo_ask": ("'{a}'은(는) 찾지 못했어요. 혹시 '{b}'을(를) 말씀하신 건가요? 맞으면 '네', 아니면 '아니요'라고 답해 주세요.",
                 "I couldn't find '{a}'. Did you mean '{b}'? Reply 'yes' or 'no'.",
                 "「{a}」は見つかりませんでした。もしかして「{b}」ですか？「はい」か「いいえ」でお答えください。",
                 "没有找到“{a}”。您是指“{b}”吗？请回答“是”或“不是”。",
                 "沒有找到「{a}」。您是指「{b}」嗎？請回答「是」或「不是」。"),
    "typo_no": ("알겠어요. 찾으시는 메뉴 이름을 다시 알려 주세요. 메뉴판에서 골라 주셔도 돼요.",
                "Got it. Please tell me the dish name again, or pick it from the menu.",
                "わかりました。メニュー名をもう一度教えてください。メニューから選んでいただいても大丈夫です。",
                "好的。请再告诉我菜名，也可以从菜单中选择。",
                "好的。請再告訴我菜名，也可以從菜單中選擇。"),
    "typo_note": ("※ '{a}'을(를) '{b}'(으)로 알아들었어요. 다른 메뉴라면 이름을 다시 알려 주세요.",
                  "※ I read '{a}' as '{b}'. If you meant another dish, please tell me its name again.",
                  "※ 「{a}」を「{b}」として理解しました。別のメニューでしたら、もう一度名前を教えてください。",
                  "※ 已将“{a}”理解为“{b}”。如果是其他菜，请再告诉我菜名。",
                  "※ 已將「{a}」理解為「{b}」。如果是其他菜，請再告訴我菜名。"),
    "find_side_note": ("※ 이 재료를 주재료로 쓰는 요리는 찾지 못해, 재료로 함께 들어가는 요리를 보여 드려요.",
                       "※ I couldn't find dishes where this is the main ingredient, so these are dishes that include it.",
                       "※ この材料が主材料の料理が見つからなかったため、材料として入っている料理を表示しています。",
                       "※ 没有找到以此为主要食材的菜，以下是含有该食材的菜。",
                       "※ 沒有找到以此為主要食材的菜，以下是含有該食材的菜。"),
    "find_mild_note": ("※ 매운 재료(고추·고추장 등) 기록이 없는 메뉴예요. 맵지 않다는 보장은 아니에요.",
                       "※ No spicy ingredients (chili, gochujang…) are recorded for these. That is not a guarantee they are mild.",
                       "※ 辛い材料（唐辛子・コチュジャンなど）の記録がない料理です。辛くない保証ではありません。",
                       "※ 这些菜没有辣味食材（辣椒、辣酱等）的记录，但不保证不辣。",
                       "※ 這些菜沒有辣味食材（辣椒、辣醬等）的記錄，但不保證不辣。"),
    "clarify": ("어떤 음식을 찾으세요? 예: '국물 요리 뭐 있어요?', '고기 요리', '면 요리', '안 매운 거', '닭 들어간 거'. 메뉴판을 찍어 주시면 그 식당 메뉴 안에서 골라 드릴게요.",
                "What are you in the mood for? e.g. 'any soups?', 'meat dishes', 'noodles', 'something not spicy', 'something with chicken'. Scan the menu and I'll pick from this restaurant's dishes.",
                "どんな料理をお探しですか？ 例:「スープ料理は？」「肉料理」「麺料理」「辛くないもの」「鶏肉入り」。メニューを撮影すれば、その店のメニューから選びます。",
                "您想吃什么样的菜？例如：“有什么汤类？”“肉类”“面食”“不辣的”“有鸡肉的”。拍下菜单，我会从这家店的菜里挑选。",
                "您想吃什麼樣的菜？例如：「有什麼湯類？」「肉類」「麵食」「不辣的」「有雞肉的」。拍下菜單，我會從這家店的菜裡挑選。"),
    "clarify_scan": ("이 식당 메뉴에는 {x}가 있어요. 어떤 쪽이 좋으세요? 예: '국물 요리 뭐 있어요?', '안 매운 거', '닭 들어간 거'",
                     "This menu has: {x}. What would you like? e.g. 'any soups?', 'something not spicy', 'something with chicken'",
                     "このメニューには {x} があります。どれがいいですか？ 例:「スープ料理は？」「辛くないもの」「鶏肉入り」",
                     "这份菜单有：{x}。您想吃哪种？例如：“有什么汤类？”“不辣的”“有鸡肉的”",
                     "這份菜單有：{x}。您想吃哪種？例如：「有什麼湯類？」「不辣的」「有雞肉的」"),
})
