import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from rag import loader, vectorstore as vs, retriever


class LocalEmbeddings(Embeddings):
    def __init__(self): self.calls=0
    def embed_documents(self,texts):
        self.calls+=len(texts)
        return [self.embed_query(t) for t in texts]
    def embed_query(self,text):
        return [1.0,float('비빔밥' in text)]+[0.0]*1534


@pytest.fixture
def local_index(tmp_path,monkeypatch):
    for key in ('RECIPE_PATH','AIHUB_PATH','MENU800_PATH'):
        path=tmp_path/(key+'.csv'); path.write_text('version 1')
        monkeypatch.setattr(loader,key,path)
    monkeypatch.setattr(vs,'VECTORSTORE_DIR',tmp_path/'chroma')
    embeddings=LocalEmbeddings()
    monkeypatch.setattr(vs,'get_embeddings',lambda:embeddings)
    chunks=[Document(page_content='비빔밥 재료: 쌀',metadata={'chunk_id':'a','menu_name':'비빔밥'}),
            Document(page_content='잡채 재료: 당면',metadata={'chunk_id':'b','menu_name':'잡채'})]
    monkeypatch.setattr(vs,'load_and_split_documents',lambda **k:chunks)
    vs.get_vectorstore.cache_clear(); retriever.clear_retriever_caches()
    yield chunks,embeddings
    vs.get_vectorstore.cache_clear(); retriever.clear_retriever_caches()


def test_content_updates_deletion_and_cache_invalidation(local_index):
    chunks,emb=local_index
    store=vs.build_vectorstore(verbose=False)
    assert emb.calls==2
    vs.build_vectorstore(verbose=False)
    assert emb.calls==2  # unchanged vectors reused
    sparse=retriever.get_sparse_retriever()
    chunks[0]=Document(page_content='비빔밥 재료: 쌀, 달걀',metadata=chunks[0].metadata)
    chunks.pop()
    loader.RECIPE_PATH.write_text('version 2')
    with pytest.raises(vs.StaleIndexError): retriever.get_sparse_retriever()
    vs.build_vectorstore(verbose=False)
    assert emb.calls==3
    assert store.get(include=['documents'])['documents']==['비빔밥 재료: 쌀, 달걀']
    assert retriever.get_sparse_retriever() is not sparse


def test_real_chroma_kiwi_bm25_weighted_rrf(local_index):
    vs.build_vectorstore(verbose=False)
    hits=retriever.retrieve_documents('비빔밥 재료')
    assert len(hits)==2
    best=hits[0].metadata
    assert best['hybrid_rrf_score']>0
    assert best['cosine_distance']>=0
    assert best['hybrid_rrf_score']<0.1
    assert 'rerank_score' not in best


def test_unverified_legacy_index_reconciles_without_embedding(local_index):
    _,emb=local_index
    vs.build_vectorstore(verbose=False)
    vs._manifest_path().unlink()
    with pytest.raises(vs.StaleIndexError): vs.load_vectorstore()
    vs.build_vectorstore(verbose=False)
    assert emb.calls==2 and vs.load_vectorstore()


def test_shipped_csv_loader_and_splitter():
    from rag.splitter import split_documents
    docs=loader.load_documents(verbose=False)
    assert len(docs)==3520   # 레시피 1,156 + AI Hub 1,564(정제본, rag_text 중복 제거) + 메뉴 800
    chunks=split_documents(docs,verbose=False)
    assert len(chunks)>=len(docs)
    assert len({c.metadata['chunk_id'] for c in chunks})==len(chunks)
    assert {d.metadata['source_type'] for d in docs}=={'recipe','menu_annotation','menu_description'}


def test_exact_menu_scope_recovers_evidence_before_top_k(local_index,monkeypatch):
    """A stored target outside both global Top-10s must reach the actual answer context."""
    chunks,emb=local_index
    chunks[:]=[Document(page_content='Rice topped with sautéed beef and vegetables.',
                       metadata={'chunk_id':'menu800_target','menu_name':'비빔밥','source':'menu800'})]
    chunks.extend(Document(page_content='비빔밥 소고기 소고기 쌀',
                           metadata={'chunk_id':f'other_{i}','menu_name':'소고기주먹밥','source':'aihub'})
                  for i in range(12))
    vs.build_vectorstore(verbose=False)
    sparse=retriever.get_sparse_retriever()
    vectorizer=sparse.vectorizer
    assert all(d.metadata['chunk_id']!='menu800_target' for d in retriever.retrieve_documents('비빔밥 소고기'))
    scoped=retriever.retrieve_documents('비빔밥 소고기',menu_name='비빔밥')
    assert [d.metadata['chunk_id'] for d in scoped]==['menu800_target']
    assert retriever.get_sparse_retriever().vectorizer is vectorizer
    assert sparse.k==retriever.SPARSE_K  # No mutation of the shared index or corpus statistics.
    from rag import pipeline,rerank
    monkeypatch.setattr(pipeline,'rewrite_query',lambda **kw:'비빔밥 소고기')
    class Chain:
        def invoke(self,payload):
            return rerank.RerankResult(scores=[rerank.DocumentScore(document_index=0,score=95,reason='Direct beef evidence')])
    monkeypatch.setattr(rerank,'get_rerank_chain',lambda:Chain())
    # 메뉴 범위를 준 RAG 파이프라인이 근거 문서를 Top-K 이전에 되찾아 재정렬까지 통과시킨다(통합본에서는 코어가 이 결과를 의미 검색 근거로 쓴다)
    result=pipeline.run_rag_pipeline('Does bibimbap contain beef?',menu_name='비빔밥')
    assert result.documents and all(d.metadata['menu_name']=='비빔밥' for d in result.documents)
    assert result.documents[0].metadata['rerank_score']==95
    assert 'sautéed beef' in result.documents[0].page_content


def test_unknown_menu_scope_does_not_substitute_similar_food(local_index):
    vs.build_vectorstore(verbose=False)
    for search_type in ('dense','sparse','hybrid'):
        assert retriever.retrieve_documents('비빔밥',search_type=search_type,menu_name='없는메뉴')==[]
