"""Compositional Korean overview requests; bounded to current read-only device states."""
import re,unicodedata

def _original_overview(text):
    if not isinstance(text,str):return False
    t=re.sub(r'\s+','',unicodedata.normalize('NFC',text)).casefold().rstrip('.!?。？！')
    if not t or len(t)>2000:return False
    # Named/specific targets, historical data and unsupported measurements keep their original route.
    if re.search(r'조명|보일러|가스|밸브|도어락|현관|히터|난방|전열|에어컨|티비|텔레비전|tv|커튼|블라인드|공기청정|청소기|오렌지파이|공유기|노트북|컴퓨터|휴대폰|서버',t):return False
    if re.search(r'어제|과거|지난|마지막|이전|기록|결과|예약|내일|나중|이따|매일|주기|온도|습도|배터리|전력|사용량|미세먼지|고장|원인|수리|위치',t):return False
    # Never turn a mixed query/control request into an overview-only success.
    if re.search(r'(?:켜|꺼)(?:줘|주|줄|라|고|버|놓|둬|야|$)|끄기|끄고|끄면|켜기|닫아|닫고|열어|열고|잠가|잠궈|잠그|해제|조절|설정|바꿔|변경|정리|제어|작동시켜|작동해|알려주지마|보여주지마|조회하지마|확인하지마|말하지마|빼고|제외|대신',t):return False
    scope=bool(re.search(r'기기|장치|가전|전자제품|전부|전체|모든|모두',t))
    status=bool(re.search(r'상태|현황|전원|켜져|꺼져|작동중|작동상태|기기상(?!으로|에서)',t))  # STT가 '기기 상태'를 '기기상'으로 줄여 듣는 경우
    asking=bool(re.search(r'알려|보여|말해|말씀|안내|읽어|살펴|봐줘|볼수|확인|조회|체크|어때|어떻|어떤|어떠|뭐',t))
    asking=asking or bool(re.search(r'(?:있어|있니|있나|있나요|있습니까|있는지)(?:요)?$',t))
    # Canonical noun-only status request is also unambiguous in this UI.
    noun_only=bool(re.fullmatch(r'(?:현재|지금)?(?:전체|모든)?(?:기기|장치|가전)(?:들)?의?(?:현재|지금)?상태',t))
    return scope and status and (asking or noun_only)


def is_overview(text):
    if _original_overview(text):return True
    if not isinstance(text,str):return False
    t=re.sub(r'\s+','',unicodedata.normalize('NFC',text)).casefold().rstrip('.!?。？！')
    # Only an explicit current observation in a sleep/departure context.
    context=bool(re.search(r'자기전|자려고|취침|잠들기전|외출|나가기전',t))
    if not context or not re.search(r'상태만|기기상만|조회만|점검만|확인만',t):return False
    # Reuse all exclusions; adding scope/status never grants control permission.
    return _original_overview('전체기기상태확인'+t)



def routine_request(text):
    """Explicit 'tidy up before sleeping/going out' requests the model was never trained on.

    Returns "sleep" / "leave_home" or None. Only a routine context plus a tidy-up word qualifies;
    named devices, negation, status-only and history requests keep their normal route.
    The routine itself still checks all nine devices and asks once before changing anything.
    """
    if not isinstance(text, str) or is_overview(text):
        return None
    t = re.sub(r'\s+', '', unicodedata.normalize('NFC', text)).casefold().rstrip('.!?。？！')
    if not t or len(t) > 200:
        return None
    if not re.search(r'정리|정돈|마무리|챙겨', t):
        return None
    if re.search(r'조명|불|보일러|가스|밸브|도어락|현관|문|히터|난방|전열|에어컨|티비|텔레비전|tv|커튼|블라인드|'
                 r'공기청정|청정기|청소기|하지마|말고|빼고|제외|취소|나중|이따|내일|결과|기록|어제|지난|상태만|조회만|확인만', t):
        return None
    if re.search(r'자기전|자려고|잘게|잘거|잘때|취침|잠들기전|잠자리|잘준비', t):
        return "sleep"
    if re.search(r'외출|나가기전|나갈게|나갈거|나갈때|집을비|출발전', t):
        return "leave_home"
    return None

STATE_LABELS = {"on": "켜짐", "off": "꺼짐", "open": "열림", "closed": "닫힘",
                "locked": "잠김", "unlocked": "잠금 해제", "cleaning": "청소 중",
                "paused": "일시정지", "stopped": "현재 위치 정지", "returning": "충전대 복귀 중",
                "docked": "충전대 대기", "unknown": "확인 안 됨"}

def describe_results(results):
    from .schemas import DEVICE_POLICY, STATE_FIELDS
    words = []
    for result in results:
        device = result["device_id"]
        if result["status"] not in {"observed", "applied", "already_satisfied"}:
            state = "확인 안 됨"
        else:
            value = (result.get("state") or {}).get(STATE_FIELDS[device], "unknown")
            state = STATE_LABELS.get(value, "확인 안 됨")
        words.append(DEVICE_POLICY[device]["label"] + " " + state)
    return "상태 확인: " + ", ".join(words) + "."
