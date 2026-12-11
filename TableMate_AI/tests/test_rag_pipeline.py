import pytest
from langchain_core.documents import Document
from rag import pipeline, rerank
from rag.filter_documents_by_score import filter_documents_by_score


def doc(score=None):
    meta={'menu_name':'비빔밥','chunk_id':'a','hybrid_rrf_score':0.016,'cosine_distance':0.2}
    if score is not None: meta['rerank_score']=score
    return Document(page_content='Rice',metadata=meta)


def test_pipeline_real_filter_and_scores(monkeypatch):
    monkeypatch.setattr(pipeline,'rewrite_query',lambda **k:'비빔밥 재료')
    monkeypatch.setattr(pipeline,'retrieve_documents',lambda **k:[doc()])
    # Exercise original rerank implementation using a fake structured-output chain.
    class Chain:
        def invoke(self,payload):
            return rerank.RerankResult(scores=[rerank.DocumentScore(document_index=0,score=88,reason='direct')])
    monkeypatch.setattr(rerank,'get_rerank_chain',lambda:Chain())
    out=pipeline.run_rag_pipeline('What is bibimbap?')
    assert out.status=='ok' and len(out.documents)==1
    m=out.documents[0].metadata
    assert m['rerank_score']==88 and m['hybrid_rrf_score']==0.016 and m['cosine_distance']==0.2
    assert m['multi_query_rrf_score']==pytest.approx(1/61)
    assert out.context and out.sources and out.candidates and out.reranked_documents


def test_retry_does_not_repeat_queries(monkeypatch):
    seen=[]
    monkeypatch.setattr(pipeline,'rewrite_query',lambda **k:pytest.fail('retry rewrote again'))
    monkeypatch.setattr(pipeline,'generate_queries',lambda **k:[' OLD query ','new query','new query'])
    monkeypatch.setattr(pipeline,'retrieve_documents',lambda **k:seen.append(k['query']) or [])
    out=pipeline.run_rag_pipeline('q',retry_query='old query',use_rewrite=False,
                                 use_multi_query=True,previous_queries=['old QUERY'])
    assert seen==['new query']
    assert out.status=='no_context'


def test_no_new_retry_query_means_no_search(monkeypatch):
    monkeypatch.setattr(pipeline,'generate_queries',lambda **k:['old'])
    monkeypatch.setattr(pipeline,'retrieve_documents',lambda **k:pytest.fail('repeated query'))
    out=pipeline.run_rag_pipeline('q',retry_query='old',use_multi_query=True,previous_queries=['old'])
    assert out.queries==[] and out.status=='no_context'


def test_rerank_error_is_not_no_context(monkeypatch):
    monkeypatch.setattr(pipeline,'rewrite_query',lambda **k:'q')
    monkeypatch.setattr(pipeline,'retrieve_documents',lambda **k:[doc()])
    def broken(**kwargs): raise RuntimeError('secret')
    monkeypatch.setattr(pipeline,'rerank_documents',broken)
    out=pipeline.run_rag_pipeline('q')
    assert out.status=='rerank_error' and out.error=='RuntimeError' and not out.documents


def test_rerank_indices_validated(monkeypatch):
    class Chain:
        def invoke(self,payload):
            return rerank.RerankResult(scores=[rerank.DocumentScore(document_index=99,score=90,reason='bad')])
    monkeypatch.setattr(rerank,'get_rerank_chain',lambda:Chain())
    with pytest.raises(ValueError): rerank.rerank_documents('q',[doc()])


def test_filter_uses_only_rerank_scale():
    assert filter_documents_by_score([doc(),doc(69)])==[]
    assert len(filter_documents_by_score([doc(70),doc(100)]))==2


def test_pipeline_passes_selected_menu_into_retrieval(monkeypatch):
    seen=[]
    monkeypatch.setattr(pipeline,'rewrite_query',lambda **kw:'비빔밥 소고기')
    monkeypatch.setattr(pipeline,'retrieve_documents',lambda **kw:seen.append(kw) or [])
    out=pipeline.run_rag_pipeline('Does bibimbap contain beef?',menu_name='비빔밥')
    assert seen[0]['menu_name']=='비빔밥'
    assert seen[0]['top_k']==10 and out.status=='no_context'
