"""Offline fixtures only; these do not measure model answer quality."""
from langchain_core.documents import Document
from rag.pipeline import RAGResult, build_context, build_sources
from src.graph import Services

TEXTS = {
 '비빔밥': '비빔밥 (Bibimbap): Rice mixed with vegetables. This sample recipe lists beef and egg.',
 '돌솥비빔밥': '돌솥비빔밥 (Dolsot Bibimbap): Mixed rice served in a hot stone pot.',
 '김치찌개': '김치찌개 (Kimchi jjigae): A stew. Menu label spicy_level: 2 of 3.',
 '잡채': '잡채 (Japchae): Glass noodles and vegetables. No complete peanut or oil information is recorded.',
}


class FakePipeline:
    def __init__(self):
        self.calls = []
        self.empty_first = False
        self.omit = set()
        self.error = None

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        from src.graph.menu_catalog import find_dishes
        names = find_dishes(kwargs['question'])
        if kwargs['menu_name']:
            names = [kwargs['menu_name']]
        docs = [Document(page_content=TEXTS[name],metadata={
            'menu_name':name,'chunk_id':name+'_0','source':'test-fixture','source_type':'recipe',
            'source_url':'https://example.org/fixture','cosine_distance':0.23,
            'hybrid_rrf_score':0.016,'multi_query_rrf_score':0.0163,
            'rerank_score':92,'rerank_reason':'mock directly relevant'})
            for name in names if name in TEXTS and name not in self.omit]
        if self.empty_first and len(self.calls)==1:
            docs=[]
        query = kwargs.get('retry_query') or ' '.join(names) + ' ' + kwargs['question']
        queries = [query+' 재료 조리법'] if kwargs['use_multi_query'] else [query]
        return RAGResult(question=kwargs['question'],rewritten_query=query,queries=queries,
                         documents=docs,context=build_context(docs),sources=build_sources(docs),
                         candidates=docs,reranked_documents=docs,status='ok' if docs else 'no_context',
                         retrieved_count=len(docs),reranked_count=len(docs),filtered_count=len(docs),elapsed_time=0.001)


class FakeLLM:
    """호출을 기록하는 가짜 LLM. 이름 추출에는 NONE, 관련성 판정에는 전부 관련 있음, 그 외에는 [FAKE] + 문맥 일부."""
    def __init__(self, fail=False, text=None):
        self.calls, self.fail, self.text = [], fail, text

    def invoke(self, messages):
        from types import SimpleNamespace
        self.calls.append(messages)
        if self.fail:
            raise RuntimeError('simulated LLM failure sk-SECRET')
        if 'GRADE-REFS' in messages[0][1]:
            return SimpleNamespace(content='1,2,3,4,5')
        if 'NONE 이라고만' in messages[0][1]:
            return SimpleNamespace(content='NONE')
        return SimpleNamespace(content=self.text or '[FAKE] ' + messages[1][1][:80].replace(chr(10), ' '))
