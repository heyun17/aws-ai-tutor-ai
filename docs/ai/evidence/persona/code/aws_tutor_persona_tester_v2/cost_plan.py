"""Estimate from project recorded prices, not a bill."""
RATES={'gpt-6-luna':(0.10,0.50),'gpt-6.2-sol':(2.00,10.00)}
def price(model,n,o):
    i,p=RATES[model];return (n*i+o*p)/1_000_000
# Count: 25 planning + 25 followup + 25 MCQ + 13 essays
# + 5 mock exams + 1 appeal decision + 1 quiz + 1 optional block review = 96 role-model calls planned.
BASE=[
 ('가상 학생: 단원당 질문·후속·객관식','gpt-6-luna',75,3000,350),
 ('가상 학생: 서술형·시험·이의 판단','gpt-6-luna',21,4500,700),
 ('튜터: Luna 생성','gpt-6-luna',50,3000,650),
 ('튜터: Sol 생성','gpt-6.2-sol',25,3500,750),
 ('튜터: 출력 하네스','gpt-6.2-sol',75,1500,80),
 ('튜터: 범위 사전 판단','gpt-6.2-sol',30,350,30),
 ('채점: Sol 최초+품질 점검','gpt-6.2-sol',26,1800,350),
 ('HITL·경계 사례 추가','gpt-6.2-sol',10,1800,250),
 ('이해도 문제 생성(1회)','gpt-6-luna',1,1800,400),
]
def estimate():
    return sum(n*price(m,i,o) for _,m,n,i,o in BASE)
if __name__=='__main__':
    for name,m,n,i,o in BASE:print(f'{name}: {n} × {m} ({i}+{o}) = ${n*price(m,i,o):.4f}')
    print(f'LLM 예상 합계: ${estimate():.4f}')
    print(f'변동 여유 30–70%: ${estimate()*1.3:.2f}–${estimate()*1.7:.2f}')
    print('Bedrock 질의 임베딩·운영 인프라 비용 및 실패 과금 별도. 학생별 튜터 $0.50/일 정책 유지.')
