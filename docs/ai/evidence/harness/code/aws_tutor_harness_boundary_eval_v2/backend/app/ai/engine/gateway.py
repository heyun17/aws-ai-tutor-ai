import httpx,json

def ask(client,model,system,user):
    try:
        r=client.post('/v1/chat/completions',json=dict(model=model,
          messages=[dict(role='system',content=system),dict(role='user',content=user)],
          reasoning_effort='low',response_format={'type':'json_object'}))
        r.raise_for_status()
        choice=r.json()['choices'][0]
        if choice['finish_reason']!='stop':raise ValueError('Incomplete')
        return json.loads(choice['message']['content'])
    except (httpx.HTTPError,KeyError,TypeError,IndexError) as exc:
        print(model,type(exc).__name__,getattr(getattr(exc,'response',None),'status_code',''))
        raise ConnectionError('Gateway error') from exc
