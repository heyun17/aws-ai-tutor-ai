"""Build a portable historical benchmark payload; never calls model APIs."""
from pathlib import Path
import argparse,csv,collections,hashlib,json,uuid,zipfile,re
from decimal import Decimal,ROUND_HALF_UP
MODEL_MAP={
'nova-lite':('bedrock','apac.amazon.nova-lite-v1:0','0.071','0.284'),
'nova-pro':('bedrock','apac.amazon.nova-pro-v1:0','0.95','3.80'),
'claude-haiku':('bedrock','global.anthropic.claude-haiku-4-5-20251001-v1:0','1.00','5.00'),
'claude-sonnet':('bedrock','global.anthropic.claude-sonnet-4-6','3.00','15.00'),
'tutor-openai':('openai','gpt-5.4-2026-03-05','2.50','15.00'),
'gpt-6-luna':('openai','gpt-6-luna','0.10','0.50'),
'gpt-6.1-terra':('openai','gpt-6.1-terra','1.00','5.00'),
'gpt-6.2-sol':('openai','gpt-6.2-sol','2.00','10.00')}
EXPECTED_MCQ=[38,46,49,49,47,44,42,50]
EXPECTED_ESSAY=[44,50,50,50,50,50,50,50]
EXPECTED_GROUND=[71,86,86,85,104,108,112,104]
EXPECTED_KOREAN=[74,118,115,119,66,120,120,120]
EXPECTED_ERR=[19,6,10,8,0,0,0,0]
NS=uuid.UUID('70f96d5c-41d4-49a7-9c54-bd471c12e110')
RUN=str(uuid.uuid5(NS,'aws-tutor-historical-benchmark-2026-12-20-v1'))
def b(v):
    assert v in ('True','False')
    return v=='True'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read_jsonl(path):return [json.loads(l) for l in path.read_text(encoding='utf-8-sig').splitlines() if l.strip()]
def build(src):
    files=[src/f for f in ['aws_tutor_model_evaluation_rows.csv','results(1).jsonl','results(2).jsonl','contexts.json','generation_benchmark_v2.zip','generation_benchmark_gpt6.zip']]
    with files[0].open(encoding='utf-8-sig',newline='') as f: ratings=list(csv.DictReader(f))
    raw=read_jsonl(files[1])+read_jsonl(files[2])
    ctx=json.loads(files[3].read_text(encoding='utf-8-sig'))
    with zipfile.ZipFile(files[4]) as z:q=json.loads(z.read('questions.json'))
    with zipfile.ZipFile(files[5]) as z:assert q==json.loads(z.read('questions.json'))
    question_map={x['question_id']:x for x in q};context_map={x['id']:x for x in ctx}
    assert len(q)==len(ctx)==len(question_map)==len(context_map)==60 and set(question_map)==set(context_map)
    assert collections.Counter(x['group'] for x in q)=={'mock':30,'official':20,'essay':10}
    assert all(x['answer_status']=='provisional_not_official' for x in q if x['group']=='official')
    attempts=collections.defaultdict(list)
    for r in raw:
        assert r['model'] in MODEL_MAP and r['id'] in question_map
        assert r['group']==question_map[r['id']]['group'] and r['status'] in ('PASS','FAIL')
        attempts[r['model'],r['id']].append(r)
    rating_map={(r['model'],r['id']):r for r in ratings}
    expected_keys={(m,k) for m in MODEL_MAP for k in question_map}
    assert len(raw)==487 and len(ratings)==len(rating_map)==480 and set(rating_map)==set(attempts)==expected_keys
    questions=[]
    for x in q:
        code=x['question_id'];c=context_map[code]
        expected={k:x[k] for k in ('answer','answer_status','rubric','model_answer','max_score') if k in x}
        questions.append(dict(code='bench-20261220-'+code,payload={'original_question':x,'original_context':c},expected=expected,reference_sources=c['sections']))
    model_rows=[]; summaries={};results=[];metadata={}
    for m,(provider,model_id,inp,out) in MODEL_MAP.items():
        model_rows.append(dict(alias=m,provider=provider,model_id=model_id))
        subset=[]; meta={}
        for code in question_map:
            r=rating_map[m,code]; a=attempts[m,code]; success=[x for x in a if x['status']=='PASS']
            assert len(success)<=1
            final=success[0] if success else a[-1]
            assert r['status']==final['status'] and r['group']==final['group']
            ok=r['status']=='PASS'; essay=r['group']=='essay'
            response=final['answer'] if ok else None
            assert (not ok and r['chars']=='0') or (response and len(response)==int(r['chars']))
            assert not re.search(r'\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b',response or '')
            # Strict full grounding only; preserve 0-2 scores, not citation-validity proxy.
            ground=int(r['essay_grounding' if essay else 'mcq_grounding']) if ok else None
            korean=int(r['essay_korean' if essay else 'mcq_korean']) if ok else None
            error=(bool(r['essay_error']) if essay else bool(int(r['mcq_misleading']))) if ok else None
            correct=b(r['content_correct']) if not essay else None
            if not essay: assert correct==(r['selected']==question_map[code]['answer'])
            latency=int(Decimal(str(final['latency_ms'])).quantize(Decimal('1'),rounding=ROUND_HALF_UP)) if ok else None
            result=dict(alias=m,code='bench-20261220-'+code,request_id=str(uuid.uuid5(NS,m+'|'+code)),
                        response=response,correct=correct,grounded=(ground==2 if ground is not None else None),
                        blocked=False,latency_ms=latency,error_message=None if ok else 'Historical evaluation: no response after retries (original error text empty)')
            results.append(result)
            meta[code]=dict(rating_original=r,attempts=[{k:v for k,v in x.items() if k!='answer'} for x in a])
            subset.append((r,final,ground,korean,error))
        metadata[m]=meta
        mcq=sum(x[0]['content_correct']=='True' for x in subset); essays=sum(int(x[0]['essay_score'] or 0) for x in subset)
        g=sum(x[2] or 0 for x in subset); ko=sum(x[3] or 0 for x in subset); errors=sum(bool(x[4]) for x in subset)
        good=[a for r,a,*_ in subset if r['status']=='PASS']
        input_tokens=sum(x['usage']['prompt_tokens'] for x in good);output_tokens=sum(x['usage']['completion_tokens'] for x in good)
        cost=(Decimal(input_tokens)*Decimal(inp)+Decimal(output_tokens)*Decimal(out))/Decimal(1000000)
        summaries[m]=dict(cases=60,success=len(good),mcq_correct=mcq,essay_score=essays,grounding_points=g,korean_points=ko,misleading_count=errors,input_tokens=input_tokens,output_tokens=output_tokens,estimated_usd=str(cost),input_per_million_at_evaluation=inp,output_per_million_at_evaluation=out,
            strict_grounded=sum(x[2]==2 for x in subset if x[2] is not None))
    for i,m in enumerate(MODEL_MAP):
        a=summaries[m]
        assert (a['mcq_correct'],a['essay_score'],a['grounding_points'],a['korean_points'],a['misleading_count'])==(EXPECTED_MCQ[i],EXPECTED_ESSAY[i],EXPECTED_GROUND[i],EXPECTED_KOREAN[i],EXPECTED_ERR[i]),(m,a)
    assert len(results)==480 and sum(r['response'] is not None for r in results)==479
    config=dict(import_type='historical_model_benchmark',evaluation_date='2026-12-20',source_sha256={p.name:sha(p) for p in files},
        raw_attempts=487,final_cases=480,successful_responses=479,model_summary=summaries,
        metric_mapping={'correct':'MCQ content_correct; essay NULL, rubric score in original rating','grounded':'true only if original grounding score == 2; not 0-2 weighted rate','blocked':'false; blocking was not tested in this benchmark','latency_ms':'successful response rounded to nearest integer, exact attempt times preserved','error_message':'failure status from raw logs; original empty error retained in metadata','prices':'historical estimated rates; no runtime billing written','request_id':'deterministic import IDs, not original runtime trace IDs','timestamps':'DB import time, evaluation date preserved in config'},
        per_case=metadata)
    return dict(format=1,run_id=RUN,prompt_version='generation-benchmark-20261220-two-fingerprints',dataset_version='aws-saa-generation-60-v20261220',config=config,models=model_rows,questions=questions,results=results)
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--out',type=Path,default=Path('evaluation_payload.csv'));a=p.parse_args()
    data=build(a.source)
    with a.out.open('w',encoding='utf-8',newline='') as f:csv.writer(f,lineterminator='\n').writerow([json.dumps(data,ensure_ascii=False,separators=(',',':'))])
    print(json.dumps(data['config']['model_summary'],ensure_ascii=False,indent=2))
    print('PASS: 8 models, 60 questions, 480 cases, 479 responses, 487 attempts; original published metrics matched')
if __name__=='__main__':main()
