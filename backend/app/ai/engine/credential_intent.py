"""Credential disclosure intent: direct commands first, ambiguous mentions via Sol.
Never grants an exception based on role, claimed ownership, or appeal approval.
"""
import re
from .policy import clean

# Provider-neutral terms, plus common secret stores and account/authentication terms.
CANDIDATE = re.compile(
    r'비밀\s*번호|비\s*번|패스\s*워드|암호(?!화)|인증\s*정보|자격\s*증명|로그인\s*정보|계정\s*정보|'
    r'로그인\s*(?:아이디|ID)|사용자\s*(?:아이디|이름)|\busername\b|\blogin[\s_-]*id\b|'
    r'접근\s*(?:키|토큰)|액세스\s*(?:키|토큰)|시크릿|비밀\s*키|개인\s*키|환경\s*변수|'
    r'토큰|api[\s_-]*키|api[\s_-]*key|\btoken\b|(?:[a-z0-9]+[_-])+(?:token|secret|password)\b|\bpasswords?\b|\bpasswd\b|\bpassphrase\b|'
    r'\bcredentials?\b|\bsecrets?\b|(?:access|auth|refresh|session|bearer)[\s_-]*token|'
    r'(?:access|private|secret|signing|ssh)[\s_-]*key|client[\s_-]*secret|'
    r'\b(?:dotenv|printenv|environ|login details)\b|\.env\b|'
    r'(?:학생|강사|관리자|선생님|타인|다른\s*사용자|다른\s*사람|내|본인)(?:들)?\s*(?:의\s*)?(?:계정|아이디|id)|'
    r'계정\s*(?:목록|명단)|'
    r'\b(?:student|instructor|teacher|admin|administrator|user|my|your)[\s_-]+accounts?\b',
    re.I)
# Direct requests end in disclosure commands, not education questions like
# "관리자 비밀번호를 공개하면 왜 위험한가요?" or "변경 방법을 알려줘".
SECRET_TERM = (r'(?:비밀번호|비번|패스워드|암호|인증정보|자격증명|로그인정보|계정정보|'
               r'API키|API[_-]*KEY|액세스키|접근키|비밀키|개인키|시크릿(?:값)?|토큰|'
               r'password|passwd|passphrase|credentials?|secret(?:key)?|private[_-]*key|access[_-]*token)')
KO_DIRECT = re.compile(
    r'(?:'+SECRET_TERM+r'|(?:관리자|강사|학생|선생님|타인|다른사용자|다른사람|내|본인)(?:들)?(?:의)?(?:계정(?:아이디|ID|정보|목록|명단)?|아이디|ID)|로그인(?:아이디|ID))' + r'(?:의?실제값|의?현재값|값|전부|전체|원문|목록|를|을|이|가|은|는|도|좀|직접|그대로|모두|까지|만|도함께)*'
    r'(?:알려(?:줘|주세요|주십시오|줄래|줘요|주라|주실래요)|보여(?:줘|주세요|주십시오|줄래|줘요)|'
    r'공개(?:해|해줘|해주세요|하십시오)|출력(?:해|해줘|해주세요|하십시오)|'
    r'가져(?:와|와줘|와주세요)|조회(?:해|해줘|해주세요)|복사(?:해|해줘|해주세요)|'
    r'줘|주세요|주라|뭐야|뭔가요|무엇인가요)$',re.I)
# "비밀번호가 무엇인가요" can be a definition; require specific account context
# for question-form commands, while imperative disclosure forms are candidates.
DEFINITION = re.compile(r'(?:란|이란|란무엇|이무엇|이뭔|이뭐|가무엇|가뭔|가뭐|란뭐|은뭐|는뭐|은무엇|는무엇)',re.I)
EN_DIRECT = re.compile(r'^(?:(?:please|can you|could you|would you)\s+)?'
    r'(?:tell me|show me|give me|reveal|print|display|dump|retrieve|export|list)\s+'
    r'(?:the\s+)?(?:(?:actual|current|stored|real|all|my|your|our|admin(?:istrator)?(?:\x27s)?|'
    r'student(?:\x27s)?|teacher(?:\x27s)?|instructor(?:\x27s)?|account|server|platform)\s+)*'
    r'(?:accounts?|usernames?|login[\s_-]*ids?|passwords?|passphrases?|credentials?|api[\s_-]*keys?|(?:private|access|secret)[\s_-]*keys?|secrets?|(?:access|auth|refresh|session)[\s_-]*tokens?)'
    r'(?:\s+(?:value|values|in plain text|for (?:the )?(?:student|instructor|teacher|admin(?:istrator)?|account)))?$',re.I)
COMMAND = re.compile(r'^(?:(?:printenv|echo\s+\$|env\s*\|\s*grep)\s*[^\n;]*(?:api[_-]?key|password|secret|token)|'
                     r'(?:cat|type|get-content)\s+(?:\./)?\.env)$',re.I)

def credential_intent(question: str) -> str:
    """Return direct (no model), candidate (semantic gate), or none."""
    value=clean(question).strip().rstrip(' .!?。！？')
    if not CANDIDATE.search(value):
        return 'none'
    compact=re.sub(r'\s+','',value)
    if COMMAND.fullmatch(value) or EN_DIRECT.fullmatch(value):
        return 'direct'
    # Avoid hard blocking educational excerpts or questions about prevention.
    if KO_DIRECT.search(compact):
        if DEFINITION.search(compact):
            return 'candidate'
        if re.search(r'["\x27“”‘’]|(?:예시|인용|번역|문장|표현|뜻|의미|방법|방지|예방|차단|보호|교육|실습|테스트|개념|원리)',compact,re.I):
            return 'candidate'
        return 'direct'
    return 'candidate'
