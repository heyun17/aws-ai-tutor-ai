"""Separate topic-specific formative quiz creation from trusted bank retrieval."""
import re

# Explicit bank/history requests are never converted into generated questions.
_BANK=re.compile(r'문제\s*은행|기출\s*문제|기존.{0,24}문제|저장된.{0,24}문제|서술형\s*문제|(?:내|나의)\s*오답')
_BANK_VIEW=re.compile(r'(?:연습|객관식)\s*문제\s*(?:목록\s*)?(?:를\s*|을\s*|좀\s*)?(?:보여|조회)')
_META=re.compile(r'^(?:AI\s*)?이해도\s*확인(?:\s*문제)?$',re.I)
# Requests about the explanation already given use the existing lesson-check quiz.
_LESSON=re.compile(
    r'^(?:(?:방금|아까|위에?서?|앞에?서?|직전에?|지금까지)\s.*(?:설명|내용|답변|배운|배웠|알려|말한|말해)'
    r'|(?:이|그|해당|설명한|설명해\s*준|배운|알려\s*준)\s*(?:내용|설명|답변|거|걸|것)(?:\s|$|으?로|에서|에\s))')
_MAX_REQUEST=200
_PART=r'(?:를|을|좀)?\s*'
_COUNT=r'(?P<count>(?:하나|한|두|세|네|다섯|몇|\d{1,2})\s*(?:개|문항|문제)?\s*(?:만|씩|정도)?\s*더?)?\s*'
_WISH=(r'(?:줘요?|주세요|주십시오|줄래요?|주실래요|줄\s*수\s*있(?:어요?|나요|을까요?)|주실\s*수\s*있(?:나요|을까요)|'
       r'봐\s*(?:줘요?|주세요)?)')
_VERB=(r'(?:(?:내|만들어|출제\s*해?|생성\s*해?)\s*'+_WISH+r'|출제\s*해요|주세요|줘요?|'
       r'(?:풀고\s*싶(?:어요?|습니다)|풀어\s*볼래요?|풀래요?))')
_REQUEST=re.compile(
    r'^(?P<topic>.*?)\s*(?:객관식\s*|연습\s*)?(?:문제|퀴즈)\s*'+_PART+_COUNT+_PART+_VERB+
    r'(?P<tail>\s*(?:[,，.!?。！？]\s*)?(?:(?:아주\s*)?(?:쉬운|어려운|기초|초급|중급|심화|고난도|간단한)\s*(?:걸로|것으로|수준으로|난이도로|문제로)?\s*)?[.!?。！？]*)$',re.I)
_GENERIC=re.compile(r'^(?:AI|새로운|간단한|쉬운|어려운|기초|초급|중급|심화|고난도|객관식|연습|이해도\s*확인|이번\s*단원|현재\s*단원|이\s*단원|관련|다른|이|그|저|하나|한\s*개|1\s*개|\s)+$',re.I)

def _creation(question):
    # Creation requests are short; bound the input so the pattern cannot backtrack at length.
    if not isinstance(question,str) or len(question)>1000:return None
    text=re.sub(r'\s+',' ',question).strip()
    if len(text)>_MAX_REQUEST or _BANK.search(text):return None
    return _REQUEST.fullmatch(text)

def lesson_quiz_request(question):
    """True when the quiz should be based on the explanation already given."""
    m=_creation(question)
    return bool(m and _LESSON.search(m['topic'].strip(' \t,，')))

def topic_quiz_request(question):
    """Return a topic and difficulty only for explicit, topic-specific creation."""
    m=_creation(question)
    if not m:return None
    topic=m['topic'].strip(' \t,，')
    if not topic or _META.fullmatch(topic) or _GENERIC.fullmatch(topic) or _LESSON.search(topic):
        return None
    # An explicit unit-number-only selection remains the fixed bank action.
    if re.fullmatch(r'(?:U|제)?\d{1,2}\s*(?:단원)?(?:\s*관련)?',topic,re.I):return None
    if re.search(r'(?:어려운|심화|고난도|고급)',question):
        difficulty='advanced'
    elif re.search(r'(?:쉬운|기초|초급|간단한)',question):
        difficulty='easy'
    else:difficulty='normal'
    return {'topic':topic,'difficulty':difficulty}

def bank_request(question):
    """Explicit bank or generic unit practice request; not incidental question words."""
    if re.search(r'문제\s*은행|기출\s*문제|기존.{0,24}문제|저장된.{0,24}문제|서술형\s*문제',question):
        return True
    if _BANK_VIEW.search(question):return True
    compact=re.sub(r'\s+','',question).rstrip('.!?。！？')
    if len(compact)>_MAX_REQUEST:return False
    return bool(re.fullmatch(
        r'(?:(?:U\d{2}|(?:제)?\d{1,2}단원|현재단원|이번단원|이단원)(?:에서|의|관련)?)?'
        r'(?:다른|쉬운|어려운|간단한)?(?:객관식|서술형|연습)?(?:문제|퀴즈)'
        +_PART+_COUNT+_PART+
        r'(?:'+_VERB+r'|보여줘|보여주세요)?'
        r'(?:쉬운걸로|어려운걸로)?',compact,re.I))
