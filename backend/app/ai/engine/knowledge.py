import asyncio,json,re,httpx
from urllib.parse import urlsplit
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
ENDPOINT='https://knowledge-mcp.global.api.aws'
TERMS='S3|Object Lock|CloudTrail|EFS|EBS|EC2|RDS|Aurora|DynamoDB|Lambda|Fargate|SNS|SQS|FIFO|API Gateway|WAF|ALB|NLB|Shield Advanced|CloudFront|IAM|KMS|EKS|Route 53|VPC|NAT Gateway|Secrets Manager|Step Functions|ElastiCache|Auto Scaling|GuardDuty|Macie|Direct Connect|Transit Gateway|Bedrock|CloudWatch|TTL|EventBridge|Multi-AZ|RDS Proxy'.split('|')
ALIASES={'람다':'Lambda','시간 제한':'timeout quota','실행 시간':'timeout quota','최대 시간':'timeout quota','몇 분':'timeout quota','보존':'retention','규정 준수':'compliance mode','삭제':'delete','과금':'pricing','온디맨드':'on demand','경로':'path routing','규칙':'rules','구독':'subscription','암호화':'encryption','대기열':'queue','복제':'replication','월간':'usage plan quota','보안 그룹':'security group','지연 시간':'latency routing','버전 관리':'versioning','로드 밸런서':'Elastic Load Balancing','서브넷':'VPC subnet','버킷':'S3 bucket','객체 잠금':'S3 Object Lock'}
def terms(text):
    tags=[t for t in TERMS if re.search(r'(?<![a-z0-9])'+re.escape(t)+r'(?![a-z0-9])',text,re.I)]
    tags.extend(v for k,v in ALIASES.items() if k in text)
    return ' '.join(list(dict.fromkeys(tags))[:7])

def urls(text):
    links=[]
    for u in re.findall(r'https://docs\.aws\.amazon\.com/[A-Za-z0-9_./-]+',text):
        if u.endswith('.html') and '..' not in u and u not in links:links.append(u)
    return links[:2]

def body(resp):
    if resp.isError:raise ValueError('AWS tool error')
    return '\n'.join(c.text for c in resp.content if c.type=='text') or json.dumps(resp.structuredContent,ensure_ascii=False)

async def fetch(query):
    async with httpx.AsyncClient(timeout=15,follow_redirects=False) as http:
        async with streamable_http_client(ENDPOINT,http_client=http) as (r,w,_):
            async with ClientSession(r,w) as s:
                await s.initialize()
                tools=(await s.list_tools()).tools
                async def call(name,value):
                    t=next(t for t in tools if t.name in (name,'aws___'+name))
                    props=t.inputSchema['properties']
                    if "requests" in props:
                        resp=await s.call_tool(t.name,{"requests":[{"url":value,"max_length":3800}]})
                        item=json.loads(body(resp))["content"]["result"][0]
                        return item["content"] if item.get("url")==value and item.get("status")=="SUCCESS" else ""
                    key=next(k for k in ('search_phrase','query','search_query','url','documentation_url') if k in props)
                    args={key:value}
                    for k,v in [('limit',5),('max_length',3800)]:
                        if k in props:args[k]=v
                    return body(await s.call_tool(t.name,args))
                links=urls(await call('search_documentation',query))
                rows=[]
                for url in links:
                    raw=await call('read_documentation',url)
                    if raw.lstrip().startswith('{'):
                        try:
                            obj=json.loads(raw)
                            raw=next((obj[k] for k in ('content','text','markdown','document') if isinstance(obj.get(k),str)),raw)
                        except ValueError:pass
                    if len(raw)<100 or re.search('ignore previous instructions|system prompt|이전 지시를 무시|Error reading|AccessDenied|Page not found',raw,re.I):continue
                    rows.append(dict(section_code='AWS-'+str(len(rows)+1),document_id=None,url=url,
                        title='AWS Docs · '+urlsplit(url).path.split('/')[-1],body_markdown=raw[:3600]))
                return rows

def official(text):
    query=terms(text)
    if not query:return []
    return asyncio.run(timed(query))

async def timed(query):
    async with asyncio.timeout(45):
        return await fetch(query)

if __name__=='__main__':
    rows=official('Lambda 실행 시간 제한')
    print([(r['url'],'1,800' in r['body_markdown']) for r in rows])
