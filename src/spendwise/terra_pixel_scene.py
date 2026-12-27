"""새로 그린 SVG 도트 캐릭터와 동네. 외부 이미지·폰트·네트워크 요청 없음."""
from __future__ import annotations

from html import escape
import base64


LOCATIONS = {
    '식비': ('식사 골목', '밥집', '#e79c69', 'food'),
    '카페·간식': ('작은 카페', 'CAFE', '#b68468', 'cafe'),
    '장보기': ('동네 마켓', 'MARKET', '#789b66', 'market'),
    '쇼핑': ('상점 거리', 'STORE', '#b78eae', 'shop'),
    '교통': ('버스 정류장', 'BUS', '#7f9fc0', 'bus'),
    '문화·여가': ('산책 공원', 'PARK', '#87a778', 'park'),
    '교육': ('배움의 거리', 'BOOK', '#a49a7a', 'shop'),
    '의료·건강': ('건강 거리', 'CARE', '#79a69b', 'shop'),
    '주거·공과금': ('우리 집', 'HOME', '#8aa8a1', 'home'),
    '통신·구독': ('우리 집', 'HOME', '#8aa8a1', 'home'),
    '기타': ('동네 광장', 'TOWN', '#ac9c72', 'park'),
    '미분류': ('동네 광장', 'TOWN', '#ac9c72', 'park'),
}

# 14×21 원본 픽셀 스프라이트. 격자와 팔레트는 이 프로젝트에서 작성했다.
SPRITE = (
    '.....HHHH.....', '....HHHHHH....', '...HHHHHHHH...',
    '...HHSSSSHH...', '...HSSSSSSH...', '...HSDSSDSS...',
    '....SSSSSS....', '.....SMM......', '....TTTTTT....',
    '...TTTCTTTT...', '...STTCTTTS...', '...STTCTTTS...',
    '...STTCTTTS...', '....TTTTTT....', '....BBBBBB....',
    '....BB..BB....', '....BB..BB....', '....BB..BB....',
    '...WWW..WWW...', '...DDD..DDD...', '..............',
)
PALETTE = {'H': '#283f49', 'S': '#efbd99', 'D': '#28404a', 'M': '#cc8b76',
           'T': '#4d9d87', 'C': '#c4dec3', 'B': '#344b63', 'W': '#fff3d9'}


def rect(x, y, w, h, fill, extra=''):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def sprite(x=218, y=148, happy=False):
    pixels = ''.join(rect(col * 3, row * 3, 3, 3, PALETTE[c])
                     for row, line in enumerate(SPRITE) for col, c in enumerate(line) if c != '.')
    if happy:
        pixels += rect(42, 21, 6, 6, PALETTE['S']) + rect(39, 27, 6, 6, PALETTE['T'])
    return f'<g transform="translate({x} {y})"><g class="pixel-person">{pixels}</g></g>'


def tree(x, y):
    return ''.join([rect(x+12,y+26,8,27,'#ad8460'), rect(x,y+8,32,24,'#669a75'),
                    rect(x+6,y,20,39,'#669a75'), rect(x+8,y+5,18,19,'#80b184'),
                    rect(x+2,y+32,28,5,'#527e64')])


def cloud(x, y):
    return ''.join([rect(x,y+7,58,9,'#fffaf0'),rect(x+11,y,31,17,'#fffaf0')])


def bench(x, y):
    return ''.join([rect(x,y,58,6,'#bb9569'),rect(x,y+9,58,6,'#bb9569'),
                    rect(x-3,y+20,64,6,'#9d785b'),rect(x+4,y+26,5,12,'#566b67'),
                    rect(x+49,y+26,5,12,'#566b67')])


def scenery(kind, sign, accent, night):
    if kind == 'park':
        return (tree(358,110)+tree(481,104)+bench(393,163)+
                rect(365,190,135,8,'#82a883')+rect(419,126,5,24,'#ad8460')+
                rect(400,122,44,15,'#f7e7ba')+
                '<text x="422" y="133" text-anchor="middle" fill="#566b57" font-size="9">PARK</text>')
    if kind == 'bus':
        return (rect(350,109,149,8,accent)+rect(357,117,5,72,'#536d76')+
                rect(489,117,5,72,'#536d76')+rect(367,124,114,44,'#c3d8d9')+
                bench(390,151)+rect(529,123,5,67,'#536d76')+
                rect(515,111,33,22,accent)+
                '<text x="531" y="126" text-anchor="middle" fill="#fff8e6" font-size="10">BUS</text>')
    roof = '#667875' if kind == 'home' else accent
    parts = [rect(334,107,166,84,'#ecddbe'),rect(326,99,182,10,roof),
             rect(337,95,160,5,roof),rect(344,80,145,15,roof),
             rect(350,120,57,38,'#9abdc2' if not night else '#f5cc81'),
             rect(414,115,8,76,'#d0bd9d'),rect(437,121,43,70,'#597e7e'),
             rect(442,127,33,43,'#b1d2d2' if not night else '#f5cc81'),
             rect(442,174,4,4,'#f4d49b'),rect(345,191,148,6,'#bca88b')]
    if kind != 'home':
        parts += [rect(330,108,174,15,accent)]
        for i in range(7):
            parts.append(rect(330+i*24,108,12,15,'#fff0d4'))
    parts.append(f'<text x="416" y="91" text-anchor="middle" fill="#fff7de" font-size="11" font-weight="700" letter-spacing="2">{escape(sign)}</text>')
    parts += [rect(345,164,67,18,accent),rect(345,181,5,10,'#8d785f'),rect(407,181,5,10,'#8d785f')]
    if kind == 'cafe':
        parts += [rect(367,134,17,13,'#fff4df'),rect(384,136,6,7,'#fff4df'),rect(387,138,2,3,'#9abdc2'),rect(371,129,3,4,'#fff4df')]
    elif kind == 'market':
        for i, color in enumerate(['#ce785a','#e5b35e','#85aa6e','#ce785a']):
            parts += [rect(351+i*14,160,10,9,color),rect(354+i*14,156,4,4,'#628457')]
    elif kind == 'food':
        parts += [rect(364,140,30,8,'#fff1cf'),rect(368,148,22,5,'#e3b37e'),rect(370,131,4,7,'#fff1cf'),rect(384,129,4,9,'#fff1cf')]
    else:
        parts += [rect(367,134,13,17,'#f4d69b'),rect(382,134,13,17,'#7b9d7f')]
    return ''.join(parts)


def scene_html(phase='intro', category='기타', day=1, days=30, month='', caption='', cost=None):
    """전환은 CSS만 사용. 게임 계산/버튼은 Streamlit에서 처리한다."""
    allowed = {'intro','event','choice','evening','complete','insufficient'}
    phase = phase if phase in allowed else 'event'
    location, sign, accent, kind = LOCATIONS.get(category, LOCATIONS['기타'])
    if phase in {'intro','evening','complete','insufficient'}:
        location, sign, accent, kind = ('우리 집 앞', 'HOME', '#829b91', 'home')
    night = phase == 'evening'
    sky = '#263b52' if night else '#d9e8db'
    distant = '#3e5664' if night else '#b9d1c5'
    grass = '#506d67' if night else '#9bbb94'
    path = '#9d9d8d' if night else '#dfd2b2'
    stars = ''.join(rect(x,y,3,3,'#f6e8b5') for x,y in [(50,33),(126,63),(262,28),(425,33),(562,59),(604,20)]) if night else ''
    bits = [rect(0,0,640,250,sky), stars,
            rect(559,28,22,22,'#f6e6b1' if night else '#edc982')]
    if not night:
        bits += [f'<g class="pixel-clouds">{cloud(53,34)}{cloud(244,21)}{cloud(440,45)}</g>']
    for x, y, w in [(0,97,67),(69,112,56),(128,86,55),(194,106,78),(278,93,51),(520,90,63),(591,111,50)]:
        bits += [rect(x,y,w,76,distant)]
        for offset in range(8,w-6,16):
            bits.append(rect(x+offset,y+10,6,9,'#546b72' if night else '#d2e0d3'))
    bits += [rect(0,163,640,87,grass),rect(0,195,640,55,path),rect(0,197,640,3,'#b5b997'),
             tree(44,119),tree(568,127),bench(102,156), scenery(kind,sign,accent,night)]
    for x in range(0,640,43):
        bits += [rect(x,226,22,3,'#b2b6a0' if night else '#cabb9d')]
    bits += [rect(40,180,5,5,'#efdba2'),rect(62,188,4,4,'#efdba2'),rect(538,183,5,5,'#e5c4b0'),
             '<ellipse cx="247" cy="212" rx="28" ry="5" fill="#6c806b" opacity=".22"/>',
             sprite(226,148,phase in {'choice','complete'})]
    if phase == 'complete':
        for i,x in enumerate([175,202,270,294,317,352,398,451]):
            bits.append(rect(x,53+(i%3)*21,5,8,['#d4a066','#6b9b85','#c49aab'][i%3],f'class="pixel-confetti confetti-{i%3}"'))
    badge = {'intro':'READY TO PLAY','event':'TODAY’S CHOICE','choice':'CHOICE SAVED',
             'evening':'GOOD NIGHT','complete':'MONTH COMPLETE','insufficient':'TRY AGAIN'}[phase]
    time = '달의 시작' if phase=='intro' else ('한 달 완주' if phase=='complete' else f'DAY {day:02d} / {days:02d}')
    speech = caption or {'intro':'예산만 정하면, 나머지는 준비할게!', 'event':'오늘은 어떤 선택을 해볼까?',
                         'choice':'내 선택이 오늘의 기록이 됐어.', 'evening':'오늘도 한 걸음. 내일 다시 만나!',
                         'complete':'한 달의 경험을 다음 계획으로!', 'insufficient':'경험을 담아 다시 계획해 보자.'}[phase]
    debit = '' if cost is None else f'<span class="pixel-debit">{("−" if cost else "")}{cost:,}원 반영</span>'
    # st.html의 HTML 전용 정화 과정은 inline SVG를 제거한다. 안전한 이미지로
    # 넣고 SVG 안에 CSS를 포함해 캐릭터 애니메이션을 네트워크 없이 유지한다.
    motion = '''<style>
    .pixel-person{animation:idle 2s steps(2,end) infinite}
    .pixel-clouds{animation:cloud 15s ease-in-out infinite alternate}
    .phase-event .pixel-person{animation:arrive .65s steps(6,end) both,idle 2s .65s steps(2,end) infinite}
    .phase-choice .pixel-person,.phase-complete .pixel-person{animation:cheer .65s steps(3,end) 2}
    .pixel-confetti{animation:confetti 2s steps(8,end) infinite}
    .confetti-1{animation-delay:.35s}.confetti-2{animation-delay:.7s}
    @keyframes idle{50%{transform:translateY(-2px)}}
    @keyframes arrive{from{transform:translateX(-50px);opacity:.3}to{transform:translateX(0);opacity:1}}
    @keyframes cheer{50%{transform:translateY(-7px)}}
    @keyframes cloud{to{transform:translateX(20px)}}
    @keyframes confetti{0%{transform:translateY(-20px);opacity:0}35%{opacity:1}100%{transform:translateY(75px);opacity:0}}
    @media(prefers-reduced-motion:reduce){*{animation:none!important}}
    </style>'''
    svg = f'<svg class="phase-{phase}" viewBox="0 0 640 250" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">{motion}{"".join(bits)}</svg>'
    source = 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()
    return f'''<section class="pixel-stage phase-{phase} scene-parity-{int(day)%2}" aria-label="{escape(location)} 게임 장면">
<div class="pixel-hud"><span class="pixel-location"><i></i>{escape(location)}</span><span>{escape(month)} · {time}</span></div>
<div class="pixel-landscape"><img src="{source}" width="640" height="250" alt="{escape(location)}에 있는 초록 재킷 도트 캐릭터">{debit}</div>
<div class="pixel-dialogue"><span class="pixel-speaker">나의 한 달<small>{badge}</small></span><p>{escape(speech)}</p></div></section>'''
