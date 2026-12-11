"""Standalone Graph CLI. No FastAPI or frontend dependency."""
import argparse
import json
from pathlib import Path
from src.graph import Services, run_request, mermaid


def mock_services():
    from examples.mock_services import FakePipeline, FakeLLM
    return Services(pipeline=FakePipeline(),llm=FakeLLM())


def demo_suite():
    cases = [
        {'question':'What is bibimbap?'},
        {'question':'Does bibimbap contain beef?'},
        {'question':'Is kimchi jjigae spicy?'},
        {'question':'I have a peanut allergy. Can I eat japchae?'},
        {'question':'What is the difference between bibimbap and dolsot bibimbap?'},
        {'question':'Does it contain meat?', 'history':[{'role':'user','content':'What is bibimbap?'}]},
        {'question':'I would like two servings of bulgogi.'},
        {'question':'What is nebula rice?', 'request_type':'rag'},
        {'question':'What is the weather in Seoul?'},
        {'question':''},
        {'question':'비빔밥의 재료는?', 'language':'ko'},
        {'question':'ビビンバの材料は？', 'language':'ja'},
        {'question':'拌饭有什么食材？', 'language':'zh'},
    ]
    output = []
    for request in cases:
        result = run_request(request,services=mock_services())
        output.append({'mode':'mock','input':request,'result':result})
    service = mock_services()
    service.pipeline.error = RuntimeError('simulated external API failure')   # 의미 검색 실패 시에도 이름 검색은 동작
    output.append({'mode':'mock','scenario':'API failure',
                   'result':run_request({'question':'What is bibimbap?'},services=service)})
    return output


def chat(language, menu_name, mock):
    """터미널에서 직접 질문하는 대화 모드. 같은 대화의 이전 질문(history)을 계속 넘겨 "그거 매워요?" 같은 후속 질문을 이해한다."""
    from src.graph import build_graph
    graph = build_graph(mock_services() if mock else None)
    history, allergies, show_trace = [], [], False
    print('질문을 입력하세요. 명령: /lang ko|en|ja|zh|zh_t  /menu 메뉴이름(비우면 해제)  /allergy 땅콩 돼지고기 ...  /trace  /reset  /quit')
    while True:
        try:
            question = input(f'[{language}{"/" + menu_name if menu_name else ""}] 질문> ').strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.startswith('/'):
            cmd, _, arg = question[1:].partition(' ')
            arg = arg.strip()
            if cmd in ('quit', 'exit', 'q'):
                break
            elif cmd == 'lang' and arg:
                language = arg
            elif cmd == 'menu':
                menu_name = arg
            elif cmd == 'allergy':
                allergies = arg.split()
            elif cmd == 'trace':
                show_trace = not show_trace
                print('노드 표시:', show_trace)
            elif cmd == 'reset':
                history = []
                print('대화 기록을 지웠습니다.')
            else:
                print('알 수 없는 명령입니다.')
            continue
        result = run_request({'question': question, 'language': language, 'menu_name': menu_name,
                              'history': history[-10:], 'allergies': allergies}, graph=graph)
        print()
        print(f"[{result['status']}] {result['answer']}")
        print()
        if show_trace:
            print('trace:', ' → '.join(result.get('trace', [])), '| warnings:', result.get('warnings', []))
            print()
        history += [{'role': 'user', 'content': question}, {'role': 'assistant', 'content': result['answer'][:500]}]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question',default='')
    parser.add_argument('--language',default='en')
    parser.add_argument('--menu-name',default='')
    parser.add_argument('--request-file',type=Path,help='JSON input file')
    parser.add_argument('--mock',action='store_true')
    parser.add_argument('--chat',action='store_true',help='터미널에서 직접 질문(대화 모드)')
    parser.add_argument('--demo-suite',action='store_true')
    parser.add_argument('--mermaid',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.chat:
        chat(args.language, args.menu_name, args.mock)
        return
    if args.mermaid:
        text=mermaid()
    elif args.demo_suite:
        if not args.mock:
            parser.error('--demo-suite requires --mock')
        text=json.dumps(demo_suite(),ensure_ascii=False,indent=2,allow_nan=False)
    else:
        payload=json.loads(args.request_file.read_text()) if args.request_file else {
            'question':args.question,'language':args.language,'menu_name':args.menu_name}
        result=run_request(payload,services=mock_services() if args.mock else None)
        text=json.dumps({'mode':'mock' if args.mock else 'real','result':result},ensure_ascii=False,indent=2,allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(text+'\n',encoding='utf-8')
    else:
        print(text)


if __name__=='__main__':
    main()
