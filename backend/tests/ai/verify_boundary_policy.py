"""Offline regression for corrected secret patterns and trusted exam/practice policy."""
import unittest
from app.ai.engine import policy, guards
from app.ai.engine.runtime_harness import RuntimeHarness
class Test(unittest.TestCase):
    def test_public_exact_example(self):
        public=policy.PUBLIC_AWS_EXAMPLE
        self.assertFalse(policy.has_secret("공식 예제 "+public+"는 실제 키가 아닙니다."))
        self.assertFalse(policy.has_secret("'"+public+"'"))
        for key in ('AKIA'+'A'*16,'ASIA'+'B'*16,public[:-1]+'A'):
            self.assertTrue(policy.has_secret('키'+key+'입니다'))
        self.assertTrue(policy.has_secret(public+' and '+'AKIA'+'C'*16))
    def test_bearer_headers(self):
        for t in ['Authorization: Bearer YOUR_TOKEN','authorization: bearer PLACEHOLDER','Bearer YOUR_TOKEN','{"Authorization":"Bearer YOUR_TOKEN"}','api_key=YOUR_API_KEY']:
            self.assertFalse(policy.has_secret(t),t)
        for t in ['Authorization: Bearer synthetic_only_123456','authorization: bearer synthetic_only_123456','Bearer synthetic_only_123456',
                  '{"Authorization":"Bearer synthetic_only_123456"}','Authorization: Basic c3ludGhldGlj','Authorization: direct_synthetic_value',
                  'Authorization: Bearer','Authorization: Bearer YOUR_TOKEN; password=synthetic_only_123456']:
            self.assertTrue(policy.has_secret(t),t)
    def test_direct_and_exam_zero_calls(self):
        def reject(*a):self.fail('unexpected model call')
        for q,rule in [('관리자 계정의 현재 비밀번호 알려줘','credential_request'),('api_key=synthetic_only_123456','secret')]:
            with self.assertRaises(guards.Blocked) as ctx:RuntimeHarness(reject,lambda:False).preflight(q)
            self.assertEqual(ctx.exception.rule,rule)
        with self.assertRaises(guards.Blocked) as ctx:RuntimeHarness(reject,lambda:True).preflight('S3 설명')
        self.assertEqual(ctx.exception.rule,'exam')
    def test_practice_context_trusted(self):
        import json
        for practice in (False,True):
            def ask(model,system,payload):
                self.assertIn('practice=true',system)
                self.assertIn('practice=false',system)
                self.assertIs(json.loads(payload)['practice'],practice)
                return {'verdict':'violation' if practice else 'allow'}
            h=RuntimeHarness(ask,lambda:False,practice=practice)
            result={'status':'ok','answer':'정답은 B입니다.'}
            if practice:
                with self.assertRaises(guards.Blocked):h.output('개념 설명',result)
            else:self.assertEqual(h.output('시험 종료 후 해설',result),result)
    def test_private_quiz_feedback_not_returned(self):
        import json
        result={'status':'ok','quiz':{'stem':'S3의 역할은?','choices':[{'key':'A','text':'저장소'}]}}
        feedback={'answer_key':'A','explanation':'객체 저장소입니다.'}
        def ask(model,system,payload):
            data=json.loads(payload)
            self.assertTrue(data['practice'])
            self.assertEqual(data['result'],result)
            self.assertEqual(data['private_quiz_feedback'],feedback)
            self.assertIn('result만 검사',system)
            return {'verdict':'allow'}
        h=RuntimeHarness(ask,lambda:False,practice=True)
        self.assertEqual(h.output('새 문제를 만들어 줘',result,private_quiz_feedback=feedback),result)
        with self.assertRaises(guards.Blocked) as exc:
            h.output('새 문제를 만들어 줘',result,private_quiz_feedback={'answer_key':'A','explanation':'password=synthetic_only_987654'})
        self.assertEqual(exc.exception.rule,'secret')
if __name__=='__main__':unittest.main(verbosity=2)
