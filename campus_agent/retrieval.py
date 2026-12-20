"""In-memory Chinese BM25, BGE bi-encoder, RRF, cross-encoder and MMR."""
import logging
import math
import os
import re
import threading
from collections import Counter
from functools import lru_cache
from .config import ROOT
from .knowledge import tokens
from .language import expand, terms

MODELS = ROOT / 'runtime' / 'models'
ENCODER = 'bge-small-zh-v1.5'
RERANKER = 'bge-reranker-base'
LOCK = threading.Lock()


@lru_cache(maxsize=2)
def engine(name):
    import onnxruntime as ort
    from tokenizers import Tokenizer
    folder = MODELS / name
    tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
    tokenizer.enable_truncation(max_length=256)
    if name == ENCODER:
        tokenizer.enable_padding(pad_id=0, pad_token='[PAD]')
    else:
        tokenizer.enable_padding(pad_id=1, pad_token='<pad>')
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = min(4, os.cpu_count() or 1)
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    session = ort.InferenceSession(str(folder / 'model_quantized.onnx'), opts,
                                   providers=['CPUExecutionProvider'])
    return tokenizer, session


def infer(name, inputs):
    import numpy as np
    tokenizer, session = engine(name)
    batches = []
    for i in range(0, len(inputs), 6):
        enc = tokenizer.encode_batch(list(inputs[i:i+6]))
        feed = {key:np.asarray([getattr(e, attr) for e in enc], dtype=np.int64)
                for key,attr in [('input_ids','ids'),('attention_mask','attention_mask')]}
        if name == ENCODER:
            feed['token_type_ids'] = np.zeros_like(feed['input_ids'])
        out = session.run(None, feed)[0]
        if name == ENCODER:
            v = out[:,0,:]
            batches.append(v / np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-9))
        else:
            batches.append(out[:,0])
    return np.concatenate(batches)


@lru_cache(maxsize=24)
def index(passages):
    return infer(ENCODER, passages)


@lru_cache(maxsize=64)
def embed_query(query):
    return infer(ENCODER, ('为这个句子生成表示以用于检索相关文章：'+query,))[0]


@lru_cache(maxsize=64)
def rerank(query, passages):
    return infer(RERANKER, tuple((query, p) for p in passages))


def features(s):
    return tokens(s) + ['w:'+w for w in terms(s)]


@lru_cache(maxsize=24)
def lexical_index(passages):
    rows = [Counter(features(p)) for p in passages]
    df = Counter(t for row in rows for t in row)
    avg = sum(row.total() for row in rows) / len(rows) or 1
    return rows, {t:math.log(1+(len(rows)-n+.5)/(n+.5)) for t,n in df.items()}, avg


def bm25(query, passages):
    rows, idf, avg = lexical_index(passages)
    q = set(features(query))
    return [sum(idf[t]*row[t]*2.5/(row[t]+1.5*(.25+.75*row.total()/avg))
                for t in sorted(q & row.keys())) for row in rows]


def excerpt(query, text):
    sentences = [s.strip() for s in re.split(r'(?<=[。！？；])|\n',text) if s.strip()]
    scores = bm25(query,tuple(sentences))
    return sentences[max(range(len(scores)), key=scores.__getitem__)]


def ranks(scores, positive=False):
    order = sorted(range(len(scores)),key=scores.__getitem__,reverse=True)
    return {i:r for r,i in enumerate(order,1) if not positive or scores[i]>0}


def rank(query, docs, anchors, method='hybrid', limit=4):
    """docs must already satisfy time, scope and version constraints."""
    if method not in ('bm25','dense','rrf','hybrid'):
        raise ValueError('未知检索方法')
    if not docs:
        return [], 'empty'
    augmented, _ = expand(query)
    passages = tuple(d['title']+' '+' '.join(d['topics'])+'。'+d['text'] for d in docs)
    lexical = bm25(augmented,passages)
    sparse = ranks(lexical,True)
    vector, dense, logits, matrix = {}, {}, {}, None
    if method != 'bm25':
        try:
            with LOCK:
                matrix = index(passages)
                vector = matrix @ embed_query(query)
            dense = ranks(vector)
        except Exception as exc:
            logging.warning('向量检索不可用，启用 BM25 (%s)',type(exc).__name__)
            method = 'fallback'
    pool = [i for i in range(len(docs)) if i in sparse or i in dense]
    fusion = {i:sum(1/(60+r[i]) for r in (sparse,dense) if i in r) for i in pool}
    shortlist = sorted(pool,key=fusion.get,reverse=True)[:6]
    # Reserve two slots for semantic-only hits, which otherwise lose both RRF votes.
    for i in list(dense)[:2]:
        if i not in shortlist:
            shortlist.append(i)
    if method == 'hybrid' and shortlist:
        try:
            with LOCK:
                logits = dict(zip(shortlist,rerank(query,tuple(passages[i] for i in shortlist))))
        except Exception as exc:
            logging.warning('重排不可用，启用融合排序 (%s)',type(exc).__name__)
            method = 'fusion_fallback'
    scores = {}
    for i in pool:
        anchored = docs[i]['id'] in anchors
        if method == 'hybrid':
            if i not in logits:
                continue
            logit = float(logits[i])
            if not anchored and (logit < -3 or vector[i] < .53):
                continue
            if not anchored and docs[i]['kind'] == 'experience' and logit < 0:
                continue
            # Retain short explicit topic hits even for synthetic / terse notes.
            scores[i] = logit + 45*fusion[i] + .45*anchored
        elif method in ('fallback','fusion_fallback'):
            if anchored:
                scores[i] = fusion[i]
        elif method == 'bm25':
            if i in sparse:
                scores[i] = lexical[i]
        elif method == 'dense':
            scores[i] = float(vector[i])
        else:
            scores[i] = fusion[i]
    chosen = []
    result = []
    while scores and len(result)<limit:
        def utility(i):
            if not chosen or method!='hybrid':
                return scores[i]
            return scores[i] - 1.5*max(float(matrix[i]@matrix[j]) for j in chosen)
        i = max(scores,key=utility)
        info = {'bm25':round(lexical[i],3), 'sparse_rank':sparse.get(i),
                'dense_rank':dense.get(i), 'cosine':round(float(vector[i]),3) if i in dense else None,
                'rrf':round(fusion[i],5), 'logit':round(float(logits[i]),3) if i in logits else None,
                'sentence':excerpt(augmented,docs[i]['text'])}
        result.append(dict(docs[i],score=round(scores.pop(i),4),match=info,applicability='applicable'))
        chosen.append(i)
    return result, method
