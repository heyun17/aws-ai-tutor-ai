import json, time, math, statistics, os, hashlib
from pathlib import Path
import boto3, psycopg
from botocore.config import Config
from psycopg.rows import dict_row

OUT=Path(__file__).parent/'results'; OUT.mkdir(exist_ok=True)
with psycopg.connect(os.environ['BENCHMARK_DATABASE_URL'], row_factory=dict_row) as db:
    db.execute('SET TRANSACTION READ ONLY')
    docs=db.execute('SELECT id::text, code, title, body_markdown FROM sections ORDER BY code').fetchall()
    qs=db.execute("SELECT q.id::text, q.code, q.kind, q.stem, array_agg(c.section_id::text ORDER BY c.section_id) AS relevant FROM questions q JOIN question_contents c ON c.question_id=q.id WHERE q.source_type='manual' GROUP BY q.id ORDER BY q.code").fetchall()
assert (len(docs),len(qs),sum(len(q['relevant']) for q in qs))==(50,90,174), 'Unexpected dataset counts; check v9.4'
assert all(set(q['relevant']) <= {d['id'] for d in docs} for q in qs)
items=[(d['id'],d['title']+'\n'+d['body_markdown'],'search_document') for d in docs]+[(q['id'],q['stem'],'search_query') for q in qs]
models=[('titan-v2','ap-northeast-2','amazon.titan-embed-text-v2:0'),('cohere-v4','ap-northeast-2','global.cohere.embed-v4:0'),('cohere-v3','ap-northeast-1','cohere.embed-multilingual-v3')]
summary=[]
for name,region,model in models:
    client=boto3.client('bedrock-runtime',region_name=region,config=Config(retries={'total_max_attempts':3,'mode':'standard'},read_timeout=60))
    cachefile=OUT/(name+'-cache.json'); cache=json.loads(cachefile.read_text(encoding='utf-8')) if cachefile.exists() else {}
    vectors={}; timings=[]; tokens=[]
    try:
        for i,(id,text,kind) in enumerate(items,1):
            key=hashlib.sha256(json.dumps([model,region,kind,text,1024],ensure_ascii=False).encode()).hexdigest()
            if key not in cache:
                if name=='titan-v2': body={'inputText':text,'dimensions':1024,'normalize':True}
                elif name=='cohere-v4': body={'texts':[text],'input_type':kind,'embedding_types':['float'],'output_dimension':1024,'truncate':'NONE'}
                else: body={'texts':[text],'input_type':kind,'truncate':'NONE'}
                start=time.perf_counter(); response=client.invoke_model(modelId=model,body=json.dumps(body),contentType='application/json',accept='application/json'); data=json.loads(response['body'].read()); elapsed=(time.perf_counter()-start)*1000
                v=data.get('embedding')
                if v is None:
                    e=data['embeddings']; v=(e['float'] if isinstance(e,dict) else e)[0]
                assert len(v)==1024 and all(math.isfinite(x) for x in v)
                norm=math.sqrt(sum(x*x for x in v)); assert norm>0
                cache[key]={'vector':[x/norm for x in v],'ms':elapsed,'tokens':data.get('inputTextTokenCount')}
                tmp=cachefile.with_suffix('.tmp'); tmp.write_text(json.dumps(cache),encoding='utf-8'); tmp.replace(cachefile)
            row=cache[key]; vectors[id]=row['vector']; timings.append(row['ms']); tokens.append(row['tokens'])
            if i%10==0: print(name,i,'/ 140',flush=True)
        details=[]
        for q in qs:
            ranked=sorted(docs,key=lambda d:sum(a*b for a,b in zip(vectors[q['id']],vectors[d['id']])),reverse=True)
            ids=[d['id'] for d in ranked]; rel=set(q['relevant']); rank=next(i for i,x in enumerate(ids,1) if x in rel)
            details.append({'code':q['code'],'kind':q['kind'],'hit1':int(rank==1),'hit3':int(rank<=3),'recall5':len(rel.intersection(ids[:5]))/len(rel),'mrr':1/rank,'top5':[d['code'] for d in ranked[:5]],'expected':[d['code'] for d in docs if d['id'] in rel]})
        def metrics(rows): return {k:round(statistics.mean(r[k] for r in rows),4) for k in ('hit1','hit3','recall5','mrr')}
        result={'model':model,'region':region,'status':'ok','metrics':metrics(details),'by_kind':{k:metrics([r for r in details if r['kind']==k]) for k in ('mcq','essay')},'query_mean_ms':round(statistics.mean(timings[50:]),2),'query_p95_ms':round(sorted(timings[50:])[math.ceil(90*.95)-1],2),'document_mean_ms':round(statistics.mean(timings[:50]),2),'input_tokens':sum(tokens) if all(t is not None for t in tokens) else None,'requests':140,'details':details}
    except Exception as e:
        result={'model':model,'region':region,'status':'incomplete','error':str(e),'completed':len(vectors)}
    (OUT/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); summary.append({k:v for k,v in result.items() if k!='details'}); print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
