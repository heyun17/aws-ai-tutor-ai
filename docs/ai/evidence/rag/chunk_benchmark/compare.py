import json, os, re, math, hashlib, statistics, time
from pathlib import Path
import boto3, psycopg
from psycopg.rows import dict_row
from botocore.config import Config
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'; OUT.mkdir(exist_ok=True)
MODEL='global.cohere.embed-v4:0'; REGION='ap-northeast-2'
old=json.loads((ROOT.parent/'embedding_benchmark/results/cohere-v4-cache.json').read_text(encoding='utf-8'))
path=OUT/'child-cache.json'; cache=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
def key(text,kind): return hashlib.sha256(json.dumps([MODEL,REGION,kind,text,1024],ensure_ascii=False).encode()).hexdigest()
def split(body):
    # Preserve headings, lists and tables as complete semantic blocks.
    blocks=[x.strip() for x in re.split(r'(?m)(?=^#{1,6}\s+)',body) if x.strip()]
    merged=[]
    for b in blocks:
        if merged and len(b)<120: merged[-1]+='\n\n'+b
        else: merged.append(b)
    if len(merged)>1 and len(merged[0])<120: merged[1]=merged[0]+'\n\n'+merged[1]; merged.pop(0)
    return merged
with psycopg.connect(os.environ['BENCHMARK_DATABASE_URL'],row_factory=dict_row) as db:
    db.execute('SET TRANSACTION READ ONLY')
    docs=db.execute('SELECT id::text, code, title, body_markdown FROM sections ORDER BY code').fetchall()
    qs=db.execute("SELECT q.id::text, q.code, q.kind, q.stem, array_agg(c.section_id::text ORDER BY c.section_id) AS relevant FROM questions q JOIN question_contents c ON c.question_id=q.id WHERE q.source_type='manual' GROUP BY q.id ORDER BY q.code").fetchall()
assert (len(docs),len(qs),sum(len(q['relevant']) for q in qs))==(50,90,174)
parents=[dict(id=d['id'],code=d['code'],text=d['title']+'\n'+d['body_markdown']) for d in docs]
children=[dict(id=d['id'],code=d['code'],text=d['title']+'\n'+b,child=i) for d in docs for i,b in enumerate(split(d['body_markdown']))]
assert all(key(d['text'],'search_document') in old for d in parents)
assert all(key(q['stem'],'search_query') in old for q in qs)
client=boto3.client('bedrock-runtime',region_name=REGION,config=Config(retries={'total_max_attempts':3,'mode':'standard'},read_timeout=60))
new=0
for i,d in enumerate(children,1):
    k=key(d['text'],'search_document')
    if k not in old and k not in cache:
        start=time.perf_counter(); r=client.invoke_model(modelId=MODEL,body=json.dumps({'texts':[d['text']],'input_type':'search_document','embedding_types':['float'],'output_dimension':1024,'truncate':'NONE'}),contentType='application/json',accept='application/json'); v=json.loads(r['body'].read())['embeddings']['float'][0]
        assert len(v)==1024 and all(math.isfinite(x) for x in v)
        norm=math.sqrt(sum(x*x for x in v)); assert norm>0
        cache[k]={'vector':[x/norm for x in v],'ms':(time.perf_counter()-start)*1000}; tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(cache),encoding='utf-8'); tmp.replace(path); new+=1
    if i%10==0 or i==len(children): print('children',i,'/',len(children),flush=True)
def vec(d):
    k=key(d['text'],'search_document'); return (old if k in old else cache)[k]['vector']
def evaluate(rows):
    details=[]; vectors=[vec(d) for d in rows]
    for q in qs:
        v=old[key(q['stem'],'search_query')]['vector']; ranked=sorted(range(len(rows)),key=lambda i:sum(a*b for a,b in zip(v,vectors[i])),reverse=True)
        unique=list(dict.fromkeys(rows[i]['id'] for i in ranked)); rel=set(q['relevant']); rank=next(i for i,x in enumerate(unique,1) if x in rel)
        details.append(dict(code=q['code'],kind=q['kind'],hit1=int(rank==1),hit3=int(rank<=3),recall5=len(rel.intersection(unique[:5]))/len(rel),mrr=1/rank,top5=unique[:5],expected=q['relevant'],top3_context_chars=sum(len(next(d['text'] for d in parents if d['id']==x)) for x in unique[:3]),child_context_chars=sum(len(rows[next(i for i in ranked if rows[i]['id']==x)]['text']) for x in unique[:3])))
    def metrics(ds): return {k:round(statistics.mean(d[k] for d in ds),4) for k in ('hit1','hit3','recall5','mrr','top3_context_chars','child_context_chars')}
    return dict(chunks=len(rows),metrics=metrics(details),by_kind={k:metrics([d for d in details if d['kind']==k]) for k in ('mcq','essay')},details=details)
a=evaluate(parents); b=evaluate(children)
result={'A_content':a,'B_paragraph_and_C_parent_child':b,'new_calls_this_run':new,'note':'B and C have identical section-level retrieval; context differs. No answer generation evaluated.'}
(OUT/'details.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
summary={k:({x:y for x,y in v.items() if x!='details'} if isinstance(v,dict) else v) for k,v in result.items()}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(summary,ensure_ascii=False,indent=2))
