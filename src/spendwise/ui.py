"""Shared presentation constants for the Streamlit shell."""

BASE_CSS = """
<style>
:root{
  --sw-primary:#0f766e;--sw-primary-dark:#0b554f;--sw-primary-soft:#e9f6f2;
  --sw-ink:#173042;--sw-muted:#5f6f7a;--sw-surface:#f7faf9;--sw-border:#d9e6e2;
}
html,body,[class*="css"]{font-family:"Pretendard","Noto Sans KR","Segoe UI",sans-serif}
.block-container{max-width:1180px;padding-top:1.1rem;padding-bottom:3rem}
h1,h2,h3,h4,p,.stMarkdown,.stButton button{word-break:keep-all;overflow-wrap:break-word}
h1{letter-spacing:-.035em}h2,h3,h4{letter-spacing:-.025em}
[data-testid="stMetric"]{background:linear-gradient(145deg,#fbfdfc,#edf7f4);border:1px solid var(--sw-border);border-radius:14px;padding:14px;box-shadow:0 5px 16px rgba(15,118,110,.05)}
.stButton button{min-height:44px;border-radius:10px;font-weight:700;line-height:1.25;white-space:normal}
.sw-hero{background:linear-gradient(125deg,var(--sw-primary-dark),var(--sw-primary) 62%,#2b8a7d);color:#fff;border-radius:20px;padding:22px 26px;margin:.25rem 0 1rem;box-shadow:0 12px 28px rgba(11,85,79,.17)}
.sw-hero-kicker{font-size:.75rem;font-weight:800;letter-spacing:.12em;color:#bfe9df;margin-bottom:.45rem}
.sw-hero h2{margin:0 0 .5rem;font-size:clamp(1.45rem,2.5vw,2rem);line-height:1.3;color:#fff}
.sw-hero p{margin:0;color:#e5f5f1;font-size:1rem;line-height:1.6;max-width:760px}
.sw-hero-pills{display:flex;flex-wrap:wrap;gap:.45rem;margin-top:.85rem}
.sw-hero-pill{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.24);padding:.28rem .6rem;border-radius:999px;font-size:.78rem;font-weight:650}
.sw-section-head{margin:1rem 0 .65rem}.sw-section-head h3{font-size:1.2rem;margin:0 0 .2rem}.sw-section-head p{margin:0;color:var(--sw-muted);font-size:.9rem}
.sw-start-head{display:flex;gap:.7rem;align-items:flex-start;margin-bottom:.35rem}.sw-start-index{display:inline-flex;align-items:center;justify-content:center;min-width:30px;height:30px;border-radius:9px;background:var(--sw-primary-soft);color:var(--sw-primary);font-weight:800;font-size:.8rem}
.sw-start-title{margin:.05rem 0 .18rem;font-size:1.25rem;line-height:1.3;color:var(--sw-ink);white-space:nowrap}.sw-start-subtitle{margin:0;color:var(--sw-muted);font-size:.88rem;line-height:1.45}
.sw-checks{display:grid;gap:.32rem;margin:.65rem 0 .85rem;color:#38505f;font-size:.87rem}.sw-checks span:before{content:"✓";display:inline-block;margin-right:.4rem;color:var(--sw-primary);font-weight:900}
.st-key-home_demo_card,.st-key-home_upload_card{background:#fff;border:1px solid var(--sw-border);border-radius:17px;padding:18px 18px 12px;box-shadow:0 8px 24px rgba(23,48,66,.06);height:100%}
.st-key-home_demo_card{border-top:4px solid var(--sw-primary)}.st-key-home_upload_card{border-top:4px solid #2c607b}
.sw-feature-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.65rem;margin:.2rem 0 1rem}
.sw-feature{background:var(--sw-surface);border:1px solid var(--sw-border);border-radius:12px;padding:12px 13px;min-width:0}.sw-feature strong{display:block;color:var(--sw-ink);font-size:.92rem;margin-bottom:.18rem}.sw-feature span{display:block;color:var(--sw-muted);font-size:.8rem;line-height:1.4}
.sw-flow{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.55rem;margin:.25rem 0 .9rem}.sw-flow-card{position:relative;background:#fff;border:1px solid var(--sw-border);border-radius:12px;padding:12px;min-width:0}.sw-flow-number{color:var(--sw-primary);font-size:.72rem;font-weight:850;letter-spacing:.04em}.sw-flow-card strong{display:block;color:var(--sw-ink);font-size:.93rem;line-height:1.3;margin:.28rem 0;white-space:nowrap}.sw-flow-card span{display:block;color:var(--sw-muted);font-size:.76rem;line-height:1.38}
.sw-step{color:var(--sw-primary);font-size:.82rem;font-weight:780;letter-spacing:.02em}.sw-quality{border-left:5px solid var(--sw-primary);background:var(--sw-primary-soft);padding:12px 15px;border-radius:10px;margin:.5rem 0 1rem}
.sw-page-bar{display:flex;align-items:center;justify-content:space-between;gap:1rem;border-bottom:1px solid var(--sw-border);padding:.2rem 0 .7rem;margin-bottom:.8rem}.sw-page-brand{font-size:.92rem;font-weight:800;color:var(--sw-primary)}.sw-page-location{font-size:.82rem;color:var(--sw-muted);text-align:right}
.sw-nav-intro{background:var(--sw-primary-soft);border-radius:10px;padding:9px 10px;margin:.35rem 0 .65rem;color:#31534d;font-size:.78rem;line-height:1.45}.sw-nav-group{font-size:.72rem;font-weight:800;letter-spacing:.08em;color:#70817f;margin:.65rem 0 .28rem;text-transform:uppercase}
.st-key-nav_menu button{width:100%;min-height:40px;justify-content:flex-start;text-align:left;border-radius:9px;padding:7px 10px;font-size:.86rem}
.sw-receipt{background:#fffdf7;border:1px solid #eadfbe;border-left:5px solid #d7a92d;border-radius:12px;padding:14px 16px;margin:.6rem 0 1rem;box-shadow:0 6px 18px rgba(93,72,18,.07)}.sw-receipt-kicker{display:block;color:#856917;font-size:.72rem;font-weight:850;letter-spacing:.06em;margin-bottom:.3rem}.sw-receipt>strong{display:block;color:var(--sw-ink);font-size:1.04rem;margin-bottom:.55rem}.sw-receipt-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.45rem}.sw-receipt-grid span{font-size:.78rem;color:var(--sw-muted)}.sw-receipt-grid b{display:block;color:var(--sw-ink);font-size:.9rem;margin-top:.1rem}.sw-receipt p{font-size:.78rem;color:var(--sw-muted);line-height:1.45;margin:.65rem 0 0}
@media(max-width:900px){.sw-feature-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.sw-flow{grid-template-columns:repeat(2,minmax(0,1fr))}.sw-flow-card:last-child{grid-column:1/-1}.sw-flow-card strong{white-space:normal}}
@media(max-width:760px){
  .block-container{padding:.7rem .75rem 2.5rem}.sw-hero{padding:18px 17px;border-radius:17px}.sw-hero h2{font-size:1.45rem}.sw-hero p{font-size:.9rem}.sw-start-title{white-space:normal;font-size:1.15rem}
  .st-key-home_demo_card,.st-key-home_upload_card{padding:15px 14px 9px}.sw-feature-grid{grid-template-columns:1fr 1fr;gap:.5rem}.sw-feature{padding:10px}.sw-flow{display:flex;flex-direction:column;gap:.45rem}.sw-flow-card{display:grid;grid-template-columns:46px minmax(0,1fr);column-gap:.5rem;padding:10px 12px}.sw-flow-number{grid-row:1/3;align-self:center}.sw-flow-card strong{margin:0;white-space:normal;font-size:.9rem}.sw-flow-card span{margin-top:.12rem}.sw-flow-card:last-child{grid-column:auto}
  [data-testid="stMetric"]{padding:11px}.stButton button{min-height:46px}.sw-page-bar{align-items:flex-start;flex-direction:column;gap:.15rem}.sw-page-location{text-align:left}
  .sw-receipt-grid{grid-template-columns:1fr 1fr}
}
@media(max-width:420px){.sw-feature-grid{grid-template-columns:1fr}.sw-hero-pills{gap:.3rem}.sw-hero-pill{font-size:.72rem}}
</style>
"""

FLOW_STEPS = [
    ("1", "거래내역 불러오기", "가상 또는 본인 소유 Excel을 선택합니다."),
    ("2", "소비 분석", "분류 근거와 데이터 품질을 확인합니다."),
    ("3", "미래 선택 비교", "생활비와 여러 선택의 영향을 비교합니다."),
    ("4", "소비 선택 게임", "Terra 마을에서 교육용 소비 선택을 체험합니다."),
    ("5", "결과 확인", "근거와 비식별 보고서를 확인합니다."),
]

HOME_FEATURES = [
    ("안전한 전처리", "암호화 Excel·열 매핑·공통 12열"),
    ("근거 있는 소비 진단", "분류 기준·데이터 품질·기간별 분석"),
    ("미래 선택 시뮬레이션", "생활비 기준선·머니 멀티버스"),
    ("맞춤 행동과 결과", "Terra 선택 게임·AI 코치·비식별 보고서"),
]

NAV_GROUPS = [
    ("시작 · 설정", (0,)),
    ("분석", (1, 2)),
    ("비교 · 선택", (3, 4)),
    ("계획 · 코칭", (5, 6)),
]
