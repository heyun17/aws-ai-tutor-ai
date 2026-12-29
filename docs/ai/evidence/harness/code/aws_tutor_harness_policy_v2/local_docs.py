"""Local AWS summaries reviewed 2026-12-21. No HTTP requests."""
import re
RULES=[
 ('U01-S05','object lock|객체 잠금|규정 준수|영구 삭제|로그 삭제'),
 ('U02-S09','dynamodb|용량 모드|프로비저닝 모드|온디맨드 모드|참여자 수'),
 ('U03-S06','fargate|파게이트|자막 추출'),
 ('U05-S08',r'waf|shield|sql 인젝션|관리형 규칙|웹 공격'),
 ('U03-S09',r'sns|팬아웃|fan.out|구독자|세 서비스'),
 ('U05-S06',r'kms|키 교체|키 자동 교체|복호화'),
 ('U03-S07','api gateway|월간|제휴사|사용량 계획|할당량|quota'),
 ('U03-S05','lambda|람다|자막 추출')]
def targets(text):
    return [k for k,p in RULES if re.search(p,text,re.I)]
def clean(row):
    # Drop outdated claims only from the tutor context. Never modify stored content.
    if row['section_code'] in ('U03-S05','U03-S06','U03-S10','REF-MX-Q12'):
        return {**row,'body_markdown':re.sub(r'[^.\n]*15분[^.\n]*\.?','',row['body_markdown'])}
    return row

