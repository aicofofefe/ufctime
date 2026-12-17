"""UFC ALERT 4.1 — ESPN scoreboard + optional fightcenter enrichment -> Supabase."""
import json
import os
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError

ESPN = "https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard"
FIGHTCENTER = "https://site.web.api.espn.com/apis/common/v3/sports/mma/ufc/fightcenter/"
STATUS = {"pre": "scheduled", "in": "live", "post": "finished"}
CARD = {"early": "early_prelims", "prelim": "prelims", "main": "main_card",
        "co": "co_main", "head": "main_event", "unknown": "unknown"}
# Common or approximate Korean spellings; other names remain in their original form.
# Add new spellings in the fighter_names_ko table; its entries take precedence.
NAME_KO = {
    "Roque Conceição":"호키 콘세이상", "Nilson Rojas":"닐손 로하스",
    "Jon Jones":"존 존스", "Tom Aspinall":"톰 아스피날",
    "Ciryl Gane":"시릴 간", "Alex Pereira":"알렉스 페레이라", "Sergei Pavlovich":"세르게이 파블로비치",
    "Magomed Ankalaev":"마고메드 안칼라예프", "Jiri Prochazka":"이리 프로하츠카",
    "Jiří Procházka":"이리 프로하츠카", "Jan Blachowicz":"얀 블라호비치",
    "Jamahal Hill":"자마할 힐", "Khalil Rountree Jr.":"칼릴 라운트리 주니어",
    "Carlos Ulberg":"카를로스 울버그", "Aleksandar Rakic":"알렉산다르 라키치",
    "Dricus Du Plessis":"드리커스 뒤 플레시", "Khamzat Chimaev":"함자트 치마예프",
    "Sean Strickland":"션 스트릭랜드", "Israel Adesanya":"이스라엘 아데산야",
    "Robert Whittaker":"로버트 휘태커", "Nassourdine Imavov":"나수르딘 이마보프",
    "Caio Borralho":"카이오 보할류", "Brendan Allen":"브렌던 앨런",
    "Paulo Costa":"파울로 코스타", "Jared Cannonier":"재러드 캐노니어",
    "Anthony Hernandez":"앤서니 에르난데스", "Reinier de Ridder":"레이니어 더 리더",
    "Islam Makhachev":"이슬람 마카체프", "Ilia Topuria":"일리아 토푸리아",
    "Charles Oliveira":"찰스 올리베이라", "Arman Tsarukyan":"아르만 차루키안",
    "Justin Gaethje":"저스틴 게이치", "Dustin Poirier":"더스틴 포이리에",
    "Max Holloway":"맥스 할로웨이", "Paddy Pimblett":"패디 핌블렛",
    "Dan Hooker":"댄 후커", "Beneil Dariush":"베닐 다리우쉬",
    "Rafael Fiziev":"라파엘 피지예프", "Mateusz Gamrot":"마테우시 감롯",
    "Michael Chandler":"마이클 챈들러", "Benoit Saint Denis":"브누아 생드니",
    "Jack Della Maddalena":"잭 델라 마달레나", "Belal Muhammad":"벨랄 무하마드",
    "Shavkat Rakhmonov":"샤브캇 라흐모노프", "Leon Edwards":"리온 에드워즈",
    "Kamaru Usman":"카마루 우스만", "Ian Machado Garry":"이안 마차도 개리",
    "Sean Brady":"션 브래디", "Joaquin Buckley":"호아킨 버클리",
    "Michael Morales":"마이클 모랄레스", "Carlos Prates":"카를로스 프라테스",
    "Gabriel Bonfim":"가브리엘 본핌", "Alexander Volkanovski":"알렉산더 볼카노프스키",
    "Movsar Evloev":"모브사르 에블로예프", "Diego Lopes":"디에고 로페스",
    "Yair Rodriguez":"야이르 로드리게스", "Steve Garcia":"스티브 가르시아",
    "Quillan Salkilld":"퀼런 살킬드", "Brian Ortega":"브라이언 오르테가",
    "Arnold Allen":"아놀드 앨런", "Josh Emmett":"조쉬 에밋",
    "Aljamain Sterling":"알저메인 스털링", "Lerone Murphy":"리론 머피",
    "Jean Silva":"장 실바", "Aaron Pico":"애런 피코", "Leroy Douglas":"리로이 더글러스",
    "Merab Dvalishvili":"메랍 드발리쉬빌리", "Petr Yan":"페트르 얀",
    "Sean O'Malley":"션 오말리", "Umar Nurmagomedov":"우마르 누르마고메도프",
    "Cory Sandhagen":"코리 샌드헤이건", "Marlon Vera":"말론 베라",
    "Song Yadong":"송 야동", "Deiveson Figueiredo":"데이베손 피게레도",
    "Mario Bautista":"마리오 바티스타", "Aiemann Zahabi":"아이먼 자하비",
    "Alexandre Pantoja":"알렉산드레 판토자", "Brandon Moreno":"브랜든 모레노",
    "Brandon Royval":"브랜든 로이발", "Manel Kape":"마넬 캅",
    "Kai Kara-France":"카이 카라프랑스", "Tatsuro Taira":"타이라 타츠로",
    "Joshua Van":"조슈아 밴", "Asu Almabayev":"아수 알마바예프",
    "Steve Erceg":"스티브 얼섹", "Valentina Shevchenko":"발렌티나 셰브첸코",
    "Zhang Weili":"장웨일리", "Alexa Grasso":"알렉사 그라소",
    "Manon Fiorot":"마농 피오로", "Erin Blanchfield":"에린 블랜치필드",
    "Natalia Silva":"나탈리아 실바", "Rose Namajunas":"로즈 나마유나스",
    "Tatiana Suarez":"타티아나 수아레스", "Amanda Lemos":"아만다 레모스",
    "Yan Xiaonan":"옌샤오난", "Mackenzie Dern":"맥켄지 던",
    "Virna Jandiroba":"비르나 잔디로바", "Kayla Harrison":"케일라 해리슨",
    "Julianna Pena":"줄리아나 페냐", "Raquel Pennington":"라켈 페닝턴",
    "Holly Holm":"홀리 홈", "Mayra Bueno Silva":"마이라 부에노 실바",
    "Park Jun-yong":"박준용", "Jun Yong Park":"박준용", "Junyong Park":"박준용",
    "Seung Woo Choi":"최승우", "Da Un Jung":"정다운", "Hyun Sung Park":"박현성",
    "Jeong Yeong Lee":"이정영", "Chang Ho Lee":"이창호", "Doo Ho Choi":"최두호",
    "Dooho Choi":"최두호", "Chung Yong Park":"박준용", "Dong Hyun Kim":"김동현",
    "Jung Chan-sung":"정찬성", "Chan Sung Jung":"정찬성",
}


def request(url, headers=None, payload=None, timeout=25):
    req = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Accept":"application/json", "User-Agent":"UFC-ALERT/4.1", **(headers or {})},
                  method="GET" if payload is None else "POST")
    try:
        with urlopen(req, timeout=timeout) as response:
            body = response.read()
            return json.loads(body) if body else None
    except HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:800]
        key = os.environ.get("SUPABASE_SECRET_KEY")
        if key:
            detail = detail.replace(key, "[REDACTED]")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from None


def norm(name):
    return "".join(c for c in unicodedata.normalize("NFKD", str(name or "")).casefold()
                   if c.isalnum() and not unicodedata.combining(c))


def textval(value):
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        return next((textval(value.get(k)) for k in ("text","displayName","name","shortName","displayValue","value")
                     if textval(value.get(k))), None)
    return None


def fighter_name(c):
    athlete = c.get("athlete") or {}
    return athlete.get("displayName") or athlete.get("fullName") or c.get("displayName")


def athlete_id(c):
    return str((c.get("athlete") or {}).get("id") or c.get("id") or "")


def state(obj):
    status = (obj.get("status") or {}).get("type") or {}
    name = str(status.get("name", "")).lower()
    if "cancel" in name or "postpon" in name:
        # Keep the proven DB status values; do not mark a cancellation completed.
        return "scheduled"
    return STATUS.get(status.get("state"))


def read_category(bout):
    for key in ("isMainEvent","mainEvent","isHeadliner"):
        if bout.get(key) is True:
            return "head"
    for key in ("isCoMainEvent","coMainEvent"):
        if bout.get(key) is True:
            return "co"
    fields = [bout.get(k) for k in ("cardSegment","cardType","card","cardTitle","notes","cardName")]
    text = json.dumps(fields, ensure_ascii=False).lower().replace("_"," ").replace("-"," ")
    if "co main" in text or "comain" in text:
        return "co"
    if "main event" in text or "headliner" in text:
        return "head"
    if "early prelim" in text:
        return "early"
    if "prelim" in text:
        return "prelim"
    if "main card" in text or '"main"' in text or bout.get("mainCard") is True:
        return "main"
    return "unknown"


def record(c):
    value = c.get("displayRecord") or (c.get("athlete") or {}).get("displayRecord")
    if isinstance(value,str) and re.search(r"\d+\s*-\s*\d+",value):
        return value
    recs=c.get("records") or c.get("record") or []
    if isinstance(recs,dict): recs=[recs]
    for rec in recs:
        if not isinstance(rec,dict):
            continue
        if rec.get("type") == "total" or str(rec.get("name","")).lower() in ("overall","total"):
            r = rec.get("summary") or rec.get("displayValue")
            if isinstance(r,str) and re.search(r"\d+\s*-\s*\d+",r):
                return r
    return None


def cm(value, feet=False):
    if value is None:
        return None
    value = str(value).strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*cm", value, re.I)
    if m: return round(float(m[1]),1)
    m = re.fullmatch(r"(\d+)\s*['′]\s*(\d+(?:\.\d+)?)\s*[\"″]?",value)
    if m: return round((int(m[1])*12+float(m[2]))*2.54,1)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:[\"″]|in(?:ches)?)?",value,re.I)
    if m and 40 <= float(m[1]) <= 100:
        return round(float(m[1])*2.54,1)
    return None


def kg(value):
    if value is None: return None
    value=str(value).strip()
    m=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(lbs?|kg)",value,re.I)
    if not m: return None
    return round(float(m[1])*(0.45359237 if m[2].lower().startswith("lb") else 1),1)


def image(value):
    if isinstance(value,dict): value=value.get("href")
    if isinstance(value,str) and value.startswith("https://a.espncdn.com/"):
        return value
    return None


def profile(c, extra, names):
    a = c.get("athlete") or {}
    ea = (extra or {}).get("athlete") or {}
    name = fighter_name(c) or fighter_name(extra or {})
    def field(key): return ea.get(key) or a.get(key)
    flag = field("flag") or {}
    country = flag.get("alt") if isinstance(flag,dict) else None
    r = record(extra or {}) or record(c)
    pic = image(field("headshot"))
    if not pic and athlete_id(c).isdigit():
        pic="https://a.espncdn.com/i/headshots/mma/players/full/"+athlete_id(c)+".png"
    return {"name":name,"name_ko":names.get(norm(name)), "espn_id":athlete_id(c),
            "record":r, "country":country, "height_cm":cm(field("displayHeight"),True),
            "reach_cm":cm(field("displayReach")), "weight_kg":kg(field("displayWeight")),
            "stance":textval(field("stance")), "division":textval(field("weightClass")),
            "image_url":pic}


def fetch_center(event):
    eid = str(event.get("id",""))
    if not eid.isdigit(): return eid, {}
    try:
        data = request(FIGHTCENTER+eid+"?"+urlencode({"region":"us","lang":"en","contentorigin":"espn"}),timeout=12)
        if isinstance(data,dict) and isinstance(data.get("cards"),dict):
            return eid,data["cards"]
    except Exception as e:
        print(f"fightcenter {eid}: enrichment unavailable; using scoreboard",flush=True)
    return eid,{}


def bout_key(bout):
    ids = sorted(athlete_id(c) for c in bout.get("competitors",[]) if athlete_id(c))
    if len(ids)==2: return tuple(ids)
    return tuple(sorted(norm(fighter_name(c)) for c in bout.get("competitors",[])))


def center_index(cards):
    by_id, by_people, main = {}, {}, []
    for key, card in cards.items():
        if not isinstance(card,dict): continue
        k=key.lower()
        group = "main" if k=="main" else ("early" if "early" in k else "prelim" if "prelim" in k else "unknown")
        for comp in card.get("competitions") or []:
            if not isinstance(comp,dict): continue
            cat=read_category(comp)
            if cat=="unknown": cat=group
            item=(comp,cat)
            if comp.get("id"): by_id[str(comp["id"])]=item
            pair=bout_key(comp)
            if len(pair)==2: by_people[pair]=item
            if group=="main" and len(pair)==2: main.append(pair)
    return by_id,by_people,main


def title_match(event_name, people):
    if len(people)!=2: return False
    title=str(event_name or "")
    m=re.search(r"([^:]+?)\s+vs\.?\s+([^:]+)$",title,re.I)
    if not m: return False
    left,right=(norm(m[1]),norm(m[2]))
    candidates=[]
    for p in people:
        n=fighter_name(p) or ""
        bits=n.split()
        if not bits: return False
        candidates.append([norm(n),norm(" ".join(bits[1:])),norm(bits[-1])])
    def part_match(fragment, opts):
        return any(x and len(x)>=3 and (fragment==x or fragment.endswith(x)) for x in opts)
    return (part_match(left,candidates[0]) and part_match(right,candidates[1])) or (part_match(left,candidates[1]) and part_match(right,candidates[0]))


def localized_title(title, names, fighters):
    # Match whole title sides, not partial surname substitutions.
    aliases = {}
    for fighter in fighters:
        full = fighter.get("name")
        if not full:
            continue
        bits = full.split()
        for alias in [full, " ".join(bits[1:]), bits[-1]]:
            if alias:
                aliases.setdefault(norm(alias), set()).add(fighter.get("name_ko") or full)
    text = re.sub(r"\bUFC Fight Night\b", "UFC 파이트 나이트", title, flags=re.I)
    m = re.fullmatch(r"(.*?:\s*)?(.+?)\s+vs\.?\s+(.+)", text, re.I)
    if not m:
        return text
    def localized_side(side):
        matches = aliases.get(norm(side), set())
        return next(iter(matches)) if len(matches)==1 else side
    return (m[1] or "") + localized_side(m[2]) + " 대 " + localized_side(m[3])


def scheduled_rounds(bout, extra, category):
    values = set()
    for obj in (bout, extra or {}):
        for key in ("scheduledRounds", "numberOfRounds"):
            raw = obj.get(key)
            if type(raw) is int and raw in (3, 5):
                values.add(raw)
            elif isinstance(raw, str) and raw in ("3", "5"):
                values.add(int(raw))
    if len(values) == 1:
        return values.pop(), "espn"
    # Conflicting upstream fields are not evidence of a confirmed length.
    title = any(obj.get(k) is True for obj in (bout, extra or {}) for k in ("isTitleFight","isChampionship","championship"))
    return (5 if category == "head" or title else 3), ("unknown" if values else "estimate")


def iso_time(value):
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result if result.tzinfo is not None else None
    except ValueError:
        return None


def valid_bout_times(bouts, event_time):
    # Reject reused event/card start times. They are not individual fight times.
    parsed = [(str(b.get("id")), iso_time(b.get("scheduledStartTime"))) for b in bouts]
    start = iso_time(event_time)
    return {bid: value.isoformat() for bid, value in parsed
            if value is not None and start is not None and value != start
            and start-timedelta(hours=4) <= value <= start+timedelta(hours=18)
            and sum(other == value for _, other in parsed) == 1}

def result_round(value):
    if isinstance(value, dict):
        value = value.get("number") or value.get("value") or value.get("displayValue")
    if type(value) is int and 1 <= value <= 5:
        return value
    if isinstance(value, str):
        match = re.fullmatch(r"\s*(?:round\s*|r\s*)?([1-5])\s*", value, re.I)
        if match:
            return int(match[1])
    return None


def finish_time(value):
    # Clock format only; do not guess units or convert a running countdown.
    if isinstance(value, dict):
        value = value.get("displayValue") or value.get("displayName") or value.get("value")
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*([0-5]):([0-5][0-9])\s*", value)
    if not match or int(match[1])*60+int(match[2]) > 300:
        return None
    return f"{int(match[1])}:{match[2]}"


def one(values):
    values = {v for v in values if v is not None}
    return next(iter(values)) if len(values)==1 else None


ROUND_IN_TEXT = re.compile(r"\b(?:round|rnd|rd|r)\s*([1-5])\b|\b([1-5])(?:st|nd|rd|th)\s+round\b", re.I)
TIME_IN_TEXT = re.compile(r"(?<![\d:])([0-5]:[0-5]\d)(?![\d:])")


def final_details(*objects):
    explicit_rounds, periods, finish_times = set(), set(), set()
    # Do not treat scheduled rounds or status.displayClock as actual elapsed finish time.
    for obj in objects:
        if state(obj) != "finished":
            continue
        st = obj.get("status") or {}
        typ = st.get("type") or {}
        for raw in (st.get("period"), st.get("round")):
            n=result_round(raw)
            if n: periods.add(n)
        for result in (st.get("result"), obj.get("result")):
            if not isinstance(result,dict):
                continue
            for key in ("round","roundNumber","finishRound","endingRound","endRound"):
                n=result_round(result.get(key))
                if n: explicit_rounds.add(n)
            for key in ("time","finishTime","endTime","roundTime","timeInRound","elapsedTime","timeElapsed"):
                t=finish_time(result.get(key))
                if t: finish_times.add(t)
        for key in ("finishRound","endingRound","endRound"):
            n=result_round(obj.get(key))
            if n: explicit_rounds.add(n)
        for key in ("finishTime","endTime","timeInRound"):
            t=finish_time(obj.get(key))
            if t: finish_times.add(t)
        for st_text in (st.get("detail"),st.get("shortDetail"),typ.get("detail"),typ.get("shortDetail")):
            if not isinstance(st_text,str):
                continue
            match=ROUND_IN_TEXT.search(st_text)
            if match:
                explicit_rounds.add(int(match[1] or match[2]))
                for m in TIME_IN_TEXT.finditer(st_text):
                    t=finish_time(m[1])
                    if t: finish_times.add(t)
    n=one(explicit_rounds) if explicit_rounds else one(periods)
    t=one(finish_times) if n else None
    return {**({"finish_round":n} if n is not None else {}),
            **({"finish_time":t} if t is not None else {})}


def fight_result(bout, extra, people):
    """Record explicit result and actual ending information, never planned round counts."""
    extra=extra or {}
    # Match enrichment to the same fighter pair before using its results.
    if bout_key(extra)!=bout_key(bout):
        extra={}
    if state(bout)!="finished":
        if state(bout)=="live":
            st=bout.get("status") or {}
            n=result_round(st.get("period")) or result_round(st.get("round"))
            return {"current_round":n} if n is not None else None
        return None
    status_fields=[]
    method=None
    for obj in [extra,bout]:
        if state(obj)!="finished":
            continue
        st=obj.get("status") or {}
        result=st.get("result") or obj.get("result") or {}
        for field in [result,st.get("type"),st.get("detail"),st.get("shortDetail"),obj.get("resultType"),obj.get("method")]:
            if field:
                status_fields.append(field)
        if not method:
            if isinstance(result,dict):
                method=textval(result.get("method") or result.get("displayName") or result.get("description"))
            if not method:
                method=textval(obj.get("method"))
    text=json.dumps(status_fields,ensure_ascii=False).lower().replace("_"," ").replace("-"," ")
    details=final_details(extra,bout)
    if re.search(r"\bno\s*contest\b|\bnot\s*contested\b",text):
        return {"red":"no_contest","blue":"no_contest","method":method,**details}
    if re.search(r"\bdraw\b",text):
        return {"red":"draw","blue":"draw","method":method,**details}
    by_person={athlete_id(c):c for c in extra.get("competitors",[])}
    winners=[]
    for i,person in enumerate(people):
        alt=by_person.get(athlete_id(person)) or {}
        if (state(bout)=="finished" and person.get("winner") is True) or (state(extra)=="finished" and alt.get("winner") is True):
            winners.append(i)
    if len(winners)==1:
        return {"red":"win" if winners[0]==0 else "loss","blue":"loss" if winners[0]==0 else "win","method":method,**details}
    return {"red":"unknown","blue":"unknown","method":method,**details}


def merge_finished_result(old, new):
    if not isinstance(old,dict) or not isinstance(new,dict):
        return new
    if new.get("red")==new.get("blue")=="unknown" and old.get("red") in ("win","loss","draw","no_contest"):
        new={**new,"red":old["red"],"blue":old["blue"]}
    same=(old.get("red"),old.get("blue"))==(new.get("red"),new.get("blue"))
    if not same:
        return new
    result={**old,**new}
    result.pop("current_round",None)
    if not new.get("method") and old.get("method"):
        result["method"]=old["method"]
    if new.get("finish_round") is not None and new.get("finish_round")!=old.get("finish_round") and "finish_time" not in new:
        result.pop("finish_time",None)
    return result


def retain_finish_details(url, headers, fights):
    # The live checker and fightcenter have complementary feeds. Preserve already
    # verified fields if the same completed bout is later returned without them.
    completed=[f for f in fights if f["status"]=="finished" and f.get("fight_result")]
    by_id={f["id"]:f for f in completed}
    ids=list(by_id)
    for i in range(0,len(ids),100):
        batch=ids[i:i+100]
        params=urlencode({"select":"id,red_profile,blue_profile,red_fighter,blue_fighter,fight_result,status","id":"in.("+",".join(map(str,batch))+")"})
        rows=request(url+"/rest/v1/fights?"+params,headers)
        if not isinstance(rows,list):
            raise RuntimeError("Unexpected existing fight result response")
        for old in rows:
            f=by_id.get(old.get("id"))
            if not f or old.get("status")!="finished": continue
            def same_side(side):
                a=(old.get(side+"_profile") or {}).get("espn_id")
                b=(f.get(side+"_profile") or {}).get("espn_id")
                return str(a)==str(b) if a and b else norm(old.get(side+"_fighter"))==norm(f.get(side+"_fighter"))
            if same_side("red") and same_side("blue"):
                f["fight_result"]=merge_finished_result(old.get("fight_result"),f["fight_result"])


def convert(events, now, centers=None, overrides=None):
    names={norm(k):v for k,v in NAME_KO.items()}
    names.update({norm(k):v for k,v in (overrides or {}).items() if v})
    event_rows,fight_rows={},{}
    for event in events:
        title=event.get("name") or event.get("shortName")
        if not title or not str(event.get("id","")).isdigit(): continue
        eid=int(event["id"]); bouts=event.get("competitions") or []
        index,pairs,main_pairs=center_index((centers or {}).get(str(eid),{}))
        venue=event.get("venue") or next((b.get("venue") for b in bouts if b.get("venue")),{})
        prepared=[]
        for position,bout in enumerate(bouts,1):
            people=bout.get("competitors") or []
            if not str(bout.get("id","")).isdigit() or len(people)!=2 or not all(fighter_name(p) for p in people): continue
            people=sorted(people,key=lambda p:p.get("order") or 0)
            pair=bout_key(bout)
            extra,ecat=index.get(str(bout["id"]),pairs.get(pair,({}, "unknown")))
            extras={athlete_id(p):p for p in extra.get("competitors") or []}
            cat=read_category(bout)
            src="espn_explicit" if cat!="unknown" else None
            if cat=="unknown" and ecat!="unknown": cat,src=ecat,"espn_card"
            if title_match(title,people) and cat not in ("head","co"):
                cat,src="head","event_title"
            prof=[profile(p,extras.get(athlete_id(p)),names) for p in people]
            prepared.append((position,bout,pair,extra,cat,src,prof))
        # Co-main is inferred only if event-title/explicit main identifies an edge
        # of the main-card list, and the adjacent bout really is in that list.
        heads=[p for _,_,p,_,cat,_,_ in prepared if cat=="head"]
        explicit_co=any(cat=="co" for _,_,_,_,cat,_,_ in prepared)
        # Use the main-card list returned by ESPN. If unavailable, keep unknown
        # categories instead of claiming a co-main based on an arbitrary bout.
        if not main_pairs:
            main_pairs=[p for _,_,p,_,cat,_,_ in prepared if cat in ("main","head","co")]
        if len(main_pairs)<2 and len(heads)==1:
            # A headline at the edge anchors the scoreboard order when
            # the separate main-card endpoint is unavailable.
            ordered=[p for _,_,p,_,_,_,_ in prepared]
            if ordered and heads[0] in (ordered[0],ordered[-1]): main_pairs=ordered
        co_pair=None
        if len(heads)==1 and not explicit_co and len(main_pairs)>1:
            if heads[0]==main_pairs[0]: co_pair=main_pairs[1]
            elif heads[0]==main_pairs[-1]: co_pair=main_pairs[-2]
        all_profiles=[]
        start=event.get("date") or event.get("startDate")
        bout_times=valid_bout_times(bouts,start)
        for position,bout,pair,extra,cat,src,prof in prepared:
            if co_pair==pair and cat in ("main","unknown"):cat,src="co","card_order"
            if cat=="unknown":src="unclassified"
            div=prof[0].get("division") or prof[1].get("division") or textval(extra.get("type")) or textval(bout.get("type"))
            rounds,rounds_source=scheduled_rounds(bout,extra,cat)
            order=bout.get("boutOrder") or bout.get("order") or position
            try: order=max(1,int(order))
            except (TypeError,ValueError):order=position
            all_profiles.extend(prof)
            fid=int(bout["id"])
            fight_rows[fid]=dict(id=fid,event_id=eid,red_fighter=prof[0]["name"],blue_fighter=prof[1]["name"],
                red_profile=prof[0],blue_profile=prof[1],division=div,category_source=src,
                card_type=CARD[cat],bout_order=order,rounds=rounds,rounds_source=rounds_source,
                estimated_start_at=bout_times.get(str(bout["id"])),
                status=state(bout) or STATUS["pre"],updated_at=now.isoformat(),
                fight_result=fight_result(bout,extra,sorted(bout.get("competitors") or [],key=lambda p:p.get("order") or 0)))
        event_rows[eid]=dict(id=eid,name=title,name_ko=localized_title(title,names,all_profiles),
                            starts_at=event.get("date") or event.get("startDate"),
                            venue=venue.get("fullName") if isinstance(venue,dict) else None,
                            status=state(event) or STATUS["pre"])
    return list(event_rows.values()),list(fight_rows.values())


def main():
    url=os.environ["SUPABASE_URL"].strip().rstrip("/").removesuffix("/rest/v1")
    key=os.environ["SUPABASE_SECRET_KEY"]
    if not key.startswith("sb_secret_"):raise RuntimeError("SUPABASE_SECRET_KEY configuration error")
    now=datetime.now(timezone.utc)
    dates=f"{now-timedelta(days=7):%Y%m%d}-{now+timedelta(days=60):%Y%m%d}"
    data=request(ESPN+"?"+urlencode({"dates":dates,"limit":100}))
    if not isinstance(data,dict) or not isinstance(data.get("events"),list):
        raise RuntimeError("Unexpected ESPN scoreboard response")
    source=data["events"]
    headers={"apikey":key}
    overrides={}
    try:
        rows=request(url+"/rest/v1/fighter_names_ko?select=english_name,korean_name",headers)
        overrides={r["english_name"]:r["korean_name"] for r in rows}
    except Exception:
        print("Korean name overrides unavailable; using built-in spellings",flush=True)
    with ThreadPoolExecutor(max_workers=4) as executor:
        centers=dict(executor.map(fetch_center,source))
    events,fights=convert(source,now,centers,overrides)
    if not events or not fights: raise RuntimeError("ESPN returned no events or fights; no writes")
    retain_finish_details(url,headers,fights)
    headers.update({"Content-Type":"application/json","Prefer":"resolution=merge-duplicates,return=minimal,missing=default"})
    for table,rows in (("events",events),("fights",fights)):
        for i in range(0,len(rows),100):
            request(f"{url}/rest/v1/{table}?on_conflict=id",headers,rows[i:i+100])
        print(f"{table}: {len(rows)} rows upserted",flush=True)
    print("Profiles with record:",sum(bool(f[k].get("record")) for f in fights for k in ("red_profile","blue_profile")),flush=True)
    print("Headliners / co-main:",sum(f["card_type"]=="main_event" for f in fights),"/",sum(f["card_type"]=="co_main" for f in fights),flush=True)
    print("UFC schedule sync completed",flush=True)


if __name__=="__main__":
    try:main()
    except Exception as exc:sys.exit(str(exc))
