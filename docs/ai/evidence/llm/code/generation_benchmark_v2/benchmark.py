import os,sys,json,time,hashlib,statistics,math,csv,re,random
from pathlib import Path
import httpx,psycopg
from psycopg.rows import dict_row
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'rag_search'))
from retrieval import embed,MODEL
P=Path(__file__).resolve().parent
models=['nova-lite','nova-pro','claude-haiku','claude-sonnet','tutor-openai']
qs=json.loads((P/'questions.json').read_text(encoding='utf-8'))
assert len(qs)==60 and len({q['question_id'] for q in qs})==60
system='당신은 AWS SAA 학습 튜터입니다. 제공된 자료를 근거로 한국어로 답하세요. 자료에 없는 사실은 추측하지 말고 근거 부족을 명시하세요. 객관식은 첫 줄에 정답: A 형식(실제 선택지 문자, 복수 정답은 D, E 형식)으로 쓰고 이유를 설명하세요. 서술형은 질문의 요구 사항을 설명하세요. 근거로 사용한 섹션 코드를 표시하세요.'
def save(path,obj):
 t=path.with_suffix('.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');t.replace(path)
cachepath=P.parent/'embedding_benchmark/results/cohere-v4-cache.json'
cache=json.loads(cachepath.read_text(encoding='utf-8')) if cachepath.exists() else {}
url=os.environ['BENCHMARK_DATABASE_URL']
contexts=[]
with psycopg.connect(url,row_factory=dict_row) as db:
 db.execute('SET TRANSACTION READ ONLY')
 assert db.execute('SELECT count(*) AS n FROM sections').fetchone()['n']==50
 for q in qs:
  text=q['stem']; key=hashlib.sha256(json.dumps([MODEL,'ap-northeast-2','search_query',text,1024],ensure_ascii=False).encode()).hexdigest()
  v=cache[key]['vector'] if key in cache else embed(text)
  rows=db.execute('''WITH scored AS (SELECT s.code,s.title,s.body_markdown,1-(c.embedding <=> %s::vector) AS similarity,c.id FROM document_chunks c JOIN documents d ON d.id=c.document_id AND d.version=c.version JOIN models m ON m.id=c.model_id JOIN sections s ON s.unit_id=c.unit_id AND s.code=c.section_code WHERE d.status='ready' AND m.active AND m.model_id=%s AND c.dimensions=1024), ranked AS (SELECT *,row_number() OVER(PARTITION BY code ORDER BY similarity DESC,id) AS rn FROM scored) SELECT code,title,body_markdown,similarity FROM ranked WHERE rn=1 ORDER BY similarity DESC,code LIMIT 3''',(json.dumps(v),MODEL)).fetchall()
  assert len(rows)==3
  context='\n\n'.join(f"[{r['code']}] {r['title']}\n{r['body_markdown']}" for r in rows)
  prompt='자료:\n'+context+'\n\n질문:\n'+text
  if 'choices' in q:prompt+='\n'+'\n'.join(x['key']+'. '+x['text'] for x in q['choices'])
  contexts.append({'id':q['question_id'],'sections':[r['code'] for r in rows],'prompt':prompt})
save(P/'contexts.json',contexts)
fingerprint=hashlib.sha256(json.dumps([qs,contexts,system,(P/'config.yaml').read_text()],ensure_ascii=False).encode()).hexdigest()
path=P/'results.jsonl'; old=[json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()] if path.exists() else []
assert all(r['fingerprint']==fingerprint for r in old),'Inputs changed; archive results.jsonl before rerun'
results={(r['id'],r['model']):r for r in old if r['status']=='PASS'}
with httpx.Client(headers={'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY']},timeout=100,trust_env=False) as client:
 for _ in range(60):
  try:
   if client.get('http://127.0.0.1:4000/health/liveliness',timeout=2).status_code==200:break
  except httpx.HTTPError:pass
  time.sleep(1)
 else:raise SystemExit('Gateway startup failed')
 for i,(q,c) in enumerate(zip(qs,contexts)):
  for model in models[i%5:]+models[:i%5]:
   k=(c['id'],model)
   if k in results:continue
   start=time.perf_counter(); row={'id':k[0],'model':model,'fingerprint':fingerprint,'group':q['group']}
   try:
    r=client.post('http://127.0.0.1:4000/v1/chat/completions',json={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':c['prompt']}],'max_tokens':1200});r.raise_for_status();d=r.json();choice=d['choices'][0];answer=choice['message']['content'];assert answer and answer.strip() and choice.get('finish_reason')!='length'
    match=re.fullmatch(r'\s*정답\s*[:：]\s*([A-E](?:\s*[,，/]\s*[A-E])*)\s*\.?\s*',answer.strip().splitlines()[0].replace('**',''))
    selected=re.findall(r'[A-E]',match.group(1)) if match else []
    valid=bool(match) and len(selected)==len(set(selected)) and all(x in {c['key'] for c in q.get('choices',[])} for x in selected)
    row.update(status='PASS',answer=answer,usage=d.get('usage') or {},mcq_correct=(int(valid and set(selected)==set(q['answer']))) if 'choices' in q else None,format_ok=valid if 'choices' in q else None)
   except Exception as e:row.update(status='FAIL',error=str(e)[:500])
   row['latency_ms']=round((time.perf_counter()-start)*1000,2)
   with path.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
   if row['status']=='PASS':results[k]=row
   print(f'{i+1}/60 {model} {row["status"]} {row["latency_ms"]}ms',flush=True)
summary=[]
for m in models:
 rows=[r for r in results.values() if r['model']==m];mc=[r for r in rows if r['mcq_correct'] is not None]; times=sorted(r['latency_ms'] for r in rows)
 summary.append({'model':m,'success':len(rows),'expected':60,'mcq_correct':sum(r['mcq_correct'] for r in mc),'mcq_success':len(mc),'mcq_expected':50,'mean_ms':statistics.mean(times) if times else None,'p95_ms':times[math.ceil(.95*len(times))-1] if times else None,'input_tokens':sum(r['usage'].get('prompt_tokens',0) for r in rows),'output_tokens':sum(r['usage'].get('completion_tokens',0) for r in rows)})
for item in summary:
 rows=[r for r in results.values() if r['model']==item['model'] and r['group']=='official']
 item.update(official_correct=sum(r['mcq_correct'] for r in rows),official_success=len(rows),official_expected=20,official_key_status='provisional_not_official')
save(P/'summary.json',summary)
# Blind review: references and retrieved evidence available; model identity separate.
review=list(results.values());random.Random(42).shuffle(review);mapping={};qmap={q['question_id']:q for q in qs};cmap={c['id']:c for c in contexts}
with (P/'review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['review_id','question_id','prompt_with_context','reference','answer','accuracy_0_2','grounding_0_2','hallucination_0_1','korean_0_2','instruction_0_2'])
 for i,r in enumerate(review,1):
  q=qmap[r['id']];mapping[str(i)]=r['model'];w.writerow([i,r['id'],cmap[r['id']]['prompt'],json.dumps(q.get('rubric',q.get('answer')),ensure_ascii=False)+' '+q.get('model_answer',''),r['answer'],'','','','',''])
save(P/'review_key.json',mapping);print(json.dumps(summary,ensure_ascii=False,indent=2));sys.exit(0 if len(results)==300 else 1)
