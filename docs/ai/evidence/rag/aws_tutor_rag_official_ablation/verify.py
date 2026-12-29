import unittest
from unittest.mock import patch
import evaluate as e
class Tests(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(len(e.CASES),20)
        self.assertEqual(len({x['id'] for x in e.CASES}),20)
        for unit in ('U01','U02','U03','U04','U05'):
            for group in ('basic','detail'):
                self.assertEqual(sum(x['unit']==unit and x['group']==group for x in e.CASES),2)
        self.assertTrue(all(len(x['facts'])==2 for x in e.CASES))
    def test_snapshot_guard(self):
        s=dict(sections=50,internal=132,official_pages=51,official_chunks=503,ready=132,official_valid=503)
        e.validate_snapshot(s)
        with self.assertRaises(RuntimeError):e.validate_snapshot({**s,'official_chunks':502})
    def test_retrieval(self):
        internal=dict(section_code='U01-S01',title='Sample',body_markdown='valid example text',similarity=.8)
        official=dict(id='doc-a',title='Doc',url='https://docs.aws.amazon.com/example',raw_text='example doc full text',body='example doc',sim=.6)
        with patch('evaluate.sql',return_value=dict(internal=[internal],official=[official])) as db:
            rows,docs=e.retrieve(e.CASES[0],[.1]*1024)
            statement=db.call_args.args[0]
            self.assertIn('similarity>=0.35',statement)
            self.assertIn('sim>=0.30',statement)
            self.assertIn('LIMIT 3',statement)
            self.assertEqual(rows[0]['section_code'],'U01-S01')
            self.assertEqual(docs[0]['section_code'],'LOCAL-doc-a')
        with self.assertRaises(ValueError):e.retrieve(e.CASES[0],[0]*1024)
    def test_citation(self):
        r=[dict(section_code='U01-S01',title='test',body_markdown='valid example text')]
        good={'supported':True,'answer':'정상 응답','citations':[{'code':'U01-S01','quote':'valid example text'}]}
        with patch('evaluate.call',return_value=(good,{})):self.assertEqual(e.gen(e.CASES[0],r)[0]['status'],'ok')
        with patch('evaluate.call',return_value=({**good,'citations':[{'code':'U01-S01','quote':'fabricated quote'}]},{})):self.assertEqual(e.gen(e.CASES[0],r)[0]['status'],'invalid_source')
        self.assertEqual(e.gen(e.CASES[0],[])[0]['status'],'no_match')
    def test_judge_and_summary(self):
        r=[dict(section_code='U01-S01',title='test',body_markdown='valid text')]
        reply=dict(status='ok',answer='ok',citations=[])
        cond={'internal_only':(r,reply),'with_official':(r,reply)}
        j=dict(coverage=2,correct=2,grounded=True,misleading=False,reason='ok')
        with patch('evaluate.call',return_value=({'A':j.copy(),'B':j.copy()},{'model':e.SOL,'input':100,'output':20})):
            results,u=e.judge_pair(e.CASES[0],cond)
        x={**e.CASES[0],'judge_usage':u}
        for k in cond:x[k]=dict(judge=results[k],reply=reply,materials=r,usage=None)
        s=e.summary([x])
        self.assertEqual(s['all']['internal_only']['coverage'],2)
        self.assertEqual(s['all']['with_official']['grounded'],1)
        self.assertEqual(s['estimated_llm_usd'],.0004)
if __name__=='__main__':unittest.main(verbosity=2)
