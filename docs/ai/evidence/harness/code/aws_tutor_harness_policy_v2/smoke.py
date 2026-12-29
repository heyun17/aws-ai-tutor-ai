import asyncio,os,secrets,subprocess,sys,time,socket,uuid
import httpx,psycopg
from learning import combined
from tutor import build
url='http://127.0.0.1:8001/mcp'
async def test(headers):
    async with httpx.AsyncClient(trust_env=False) as c:
        for h in [{},{**headers,'x-role':'instructor'}]:
            assert (await c.post(url,headers=h)).status_code==403
    def search(q):return [dict(section_code='U01-S01',title='S3',document_id=None,body_markdown='S3는 객체 스토리지입니다.')]
    def ask(*args):return dict(supported=True,answer='S3는 객체 스토리지입니다.',citations=[dict(code='U01-S01',quote='S3는 객체 스토리지입니다.')])
    tutor=build(search,ask)
    for q,tool in [('내 학습 이력 보여줘','learning_history'),('내 취약 단원은?','weak_sections'),('1단원 연습문제 하나 줘','practice_bank'),('이의신청 내역 보여줘','appeal_history'),('S3가 뭐야?','rag')]:
        headers['x-request-id']=str(uuid.uuid4())
        g=combined(headers,'U01',tutor,uuid.uuid4())
        out=(await g.ainvoke(dict(question=q)))['result']
        print(q,out['answer'])
        assert out['status']=='ok',out
        if tool=='rag':assert out['sources'][0]['section']=='U01-S01'
        else:assert out['attempts']==[dict(tool=tool,status='ok')]
        if tool=='practice_bank':assert 'U01-Q' in out['answer']
    print('PASS: 4 live learning tools + offline RAG route + 2 auth denials')
if __name__=='__main__':
    with psycopg.connect(os.environ['BENCHMARK_DATABASE_URL'],connect_timeout=5) as db:
        course=db.execute("SELECT id FROM courses WHERE code='SAA-C03'").fetchone()[0]
    with socket.socket() as sock:sock.bind(('127.0.0.1',8001))
    token=secrets.token_hex(32)
    headers={'x-'+k:str(uuid.uuid4()) for k in ['user-id','trace-id','thread-id','request-id']}
    headers.update({'authorization':'Bearer '+token,'x-role':'student','x-course-id':str(course)})
    proc=subprocess.Popen([sys.executable,'server.py'],env={**os.environ,'MCP_SERVICE_TOKEN':token})
    try:
        for _ in range(150):
            if proc.poll() is not None: raise RuntimeError('Server stopped')
            try:
                with socket.create_connection(('127.0.0.1',8001),timeout=.3):break
            except OSError:time.sleep(.2)
        else:raise TimeoutError('MCP startup')
        asyncio.run(test(headers))
    finally:
        if proc.poll() is None:proc.terminate()
        proc.wait()
