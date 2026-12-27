"""앱에 포함한 원본 게임 화면. Node나 외부 CDN 없이 실행한다."""
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).with_name('terra_town_assets')


def asset(name):
    return (ASSETS / name).read_text(encoding='utf-8')


town = st.components.v2.component(
    'spendwise_integrated_town',
    html='<div class="town-mount"></div>',
    css=asset('game.css'),
    js='\n'.join(asset(name) for name in ('background.js', 'sprites.js', 'playback.js', 'game.js')),
)
