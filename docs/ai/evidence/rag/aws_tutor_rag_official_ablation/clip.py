import re
def excerpt(parent,child,query,limit=3000):
    if len(parent)<=limit:return parent
    # Preserve the parent text around the matched child, including adjacent paragraphs.
    pivot=parent.find(child)
    if pivot<0:return child[:limit]
    anchor=0
    if len(child)>limit:
        words=re.findall(r'[A-Za-z]{4,}',query)
        if re.search('시간|몇 초|몇 분|최대',query):words+=['timeout','maximum']
        anchor=next((m.start() for w in words if (m:=re.search(re.escape(w),child,re.I))),0)
    start=max(0,min(len(parent)-limit,pivot+anchor-350))
    return parent[start:start+limit]

