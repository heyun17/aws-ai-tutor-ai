"""No external dependencies or model calls."""
import json,sys,unittest
from pathlib import Path
from app.ai.engine.quiz_intent import topic_quiz_request,bank_request
from app.ai.engine.quiz import generate,public,answer
from app.ai.engine.policy import inspect_text
Q='rds에 넣을 sql관련 문제 하나 내줘 쉬운 걸로'
def fixture():
    return dict(stem='SELECT 문에서 행을 고르는 절은?',choices=[dict(key=k,text=v) for k,v in zip('ABCD',['WHERE','ORDER BY','CREATE','DROP'])],answer_key='A',explanation='WHERE는 조건에 맞는 행을 선택합니다.')
class Tests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(topic_quiz_request(Q),{'topic':'rds에 넣을 sql관련','difficulty':'easy'})
        self.assertFalse(bank_request(Q))
    def test_topic_variants(self):
        for q in ('SQL 객관식 문제 내줘','S3 연습문제 하나 만들어 줘','VPC 퀴즈 내주세요','EC2 문제 하나 출제해줘'):
            with self.subTest(q=q):self.assertTrue(topic_quiz_request(q));self.assertFalse(bank_request(q))
        self.assertEqual(topic_quiz_request('SQL 관련 어려운 문제 하나 내줘')['difficulty'],'advanced')
    def test_bank(self):
        for q in ('문제은행에서 문제 하나 내줘','문제 하나 내줘','2단원 문제 하나 내줘','서술형 문제 내줘','기존 SQL 문제 보여줘'):
            with self.subTest(q=q):self.assertIsNone(topic_quiz_request(q));self.assertTrue(bank_request(q))
    def test_other(self):
        for q in ('이해도 확인 문제 내줘','SELECT 구문 설명해줘','SQL 문제 하나 풀었는데 설명해줘','퀴즈가 잘못된 것 같아','내 취약 단원 알려줘'):
            with self.subTest(q=q):self.assertIsNone(topic_quiz_request(q));self.assertFalse(bank_request(q))
    def test_generated_quiz(self):
        calls=[]
        def ask(model,prompt,payload):
            calls.append(model)
            data=json.loads(payload);self.assertEqual(data['topic'],'RDS SQL');self.assertEqual(data['difficulty'],'easy')
            return fixture()
        q=generate(ask,{'answer':'WHERE 조건으로 행을 선택한다.','provenance':'general_it'},'RDS SQL','easy')
        self.assertEqual(calls,['gpt-6-luna'])
        self.assertNotIn('answer_key',public(q));self.assertNotIn('explanation',public(q))
        a=answer(q,'B');self.assertFalse(a['correct']);self.assertFalse(a['official_score']);self.assertEqual(a['answer_key'],'A')
    def test_fallback(self):
        calls=[]
        def ask(m,*_):
            calls.append(m);return {'supported':False} if m=='gpt-6-luna' else fixture()
        lesson={'answer':'SQL 설명','provenance':'general_it'}
        generate(ask,lesson,'SQL','easy')
        self.assertEqual(calls,['gpt-6-luna','gpt-6.2-sol'])
        calls.clear();generate(ask,lesson,'SQL','advanced')
        self.assertEqual(calls,['gpt-6.2-sol'])
    def test_secret(self):
        self.assertFalse(inspect_text(Q,output=False,exam_active=False).blocked)
        self.assertTrue(inspect_text(Q,output=False,exam_active=True).blocked)
if __name__=='__main__':unittest.main(verbosity=2)
