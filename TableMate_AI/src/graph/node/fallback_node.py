from src.ordering.common import WARNINGS
from .common import mark, finish

# Status-specific messages, not a generic no-data response for service errors.
MESSAGES = {
'en': ['Please enter a food question or select a menu.', 'Please check the input format and language.',
       'Please specify the dish; for a comparison, identify both dishes.',
       'I can help with Korean food, menu images and Korean ordering phrases.',
       'I could not confirm the requested dish information in the sources. Please check the menu name.',
       'The food search service is unavailable. Please try again later.',
       'The language model is unavailable. Please try again later.',
       'Menu image recognition failed. Please use a clear image.',
       'No OCR provider is configured. Menu image recognition is not available.'],
'ko': ['음식 질문을 입력하거나 메뉴를 선택해 주세요.','입력 형식과 언어를 확인해 주세요.',
       '메뉴명을 알려 주세요. 비교 시 두 메뉴를 모두 지정해 주세요.','한국 음식, 메뉴판 이미지, 한국어 주문 문장을 도와드릴 수 있습니다.',
       '자료에서 요청하신 음식 정보를 확인할 수 없습니다. 메뉴명을 확인해 주세요.',
       '음식 검색 서비스에 문제가 있습니다. 잠시 후 다시 시도해 주세요.','언어 모델 호출에 실패했습니다. 잠시 후 다시 시도해 주세요.',
       '메뉴판 인식에 실패했습니다. 선명한 이미지를 사용해 주세요.','OCR 공급자가 설정되지 않아 메뉴판을 인식할 수 없습니다.'],
'ja': ['料理について質問するか、メニューを選んでください。','入力形式と言語を確認してください。',
       '料理名を指定してください。比較する場合は両方の料理名が必要です。','韓国料理、メニュー画像、韓国語の注文文をお手伝いできます。',
       '資料で該当する料理の情報を確認できません。料理名を確認してください。','検索サービスを利用できません。後でもう一度お試しください。',
       '言語モデルを利用できません。後でもう一度お試しください。','画像認識に失敗しました。鮮明な画像を使用してください。',
       'OCRプロバイダーが設定されていません。'],
'zh': ['请输入食品问题或选择菜单。','请检查输入格式和语言。','请提供菜名，比较时请提供两道菜名。',
       '我可以帮助您了解韩国料理、识别菜单图片以及生成韩语点餐用语。','无法在资料中确认该菜品的信息，请确认菜名。',
       '食品搜索服务暂时不可用，请稍后重试。','语言模型暂时不可用，请稍后重试。','菜单识别失败，请使用清晰的图片。','未配置OCR服务。'],
'zh_t': ['請輸入食品問題或選擇菜單。','請檢查輸入格式和語言。','請提供菜名，比較時請提供兩道菜名。',
         '我可以協助您了解韓國料理、辨識菜單圖片以及產生韓語點餐用語。','無法在資料中確認該菜品的資訊，請確認菜名。',
         '食品搜尋服務暫時無法使用，請稍後重試。','語言模型暫時無法使用，請稍後重試。','菜單辨識失敗，請使用清晰的圖片。','未設定OCR服務。']}
STATUS_INDEX = {'empty_input':0,'invalid_input':1,'need_menu':2,'out_of_scope':3,'no_context':4,
                'retrieval_error':5,'model_error':6,'vision_error':7,'vision_unavailable':8}


def safety_notice(language):
    if language=='zh_t':
        return '食材及烹調方式因餐廳而異。請向店員確認過敏原及交叉接觸風險；本資訊不保證食品安全。'
    return WARNINGS.get(language,WARNINGS['en'])


def fallback_node(state):
    status = state.get('status','out_of_scope')
    if status not in STATUS_INDEX:
        status = 'out_of_scope'
    lang = state.get('language','en')
    return {'answer':MESSAGES.get(lang,MESSAGES['en'])[STATUS_INDEX[status]],'status':status,
            'documents':[],'context':'','sources':[],'trace':mark(state,'fallback'),**finish(state)}
