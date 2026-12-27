"""Structured Korean content. Prices, game actions and balances stay in the local engine."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

MODEL = 'gpt-6.1-terra'

Activity = Literal['회식·뒤풀이', '친구와 식사', '카페 약속', '팀플 회의', '통학 수업',
                   '시험·도서관 공부', '동아리 모임', '영화·공연', '장보기', '선물 준비',
                   '지출 없는 일정', '기타 일정']
Category = Literal['식비', '교통', '카페·간식', '문화·여가', '장보기', '쇼핑', '편의점']


class ModelText(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


def phrase(value, maximum):
    value = ' '.join(value.split())
    if not (1 <= len(value) <= maximum) or not re.search(r'[가-힣]', value):
        raise ValueError('한국어 문장의 길이를 확인해 주세요.')
    if re.search(r'https?://|www\.|[<>{}\x00-\x1f]|[0-9][0-9,.\s]*[만천백]?\s*원|'
                 r'(?:천|만|백|십)\s*원|₩|\$|\d{5}|sk-[A-Za-z0-9_-]+|[\w.]+@[\w.-]+', value, re.I):
        raise ValueError('문장에 링크, 식별 정보 또는 별도 금액이 들어 있어요.')
    return value


class Expense(ModelText):
    category: Category
    units: Literal[1, 2, 3]
    basis: Literal['중앙값', '낮은 가격대', '명시한 금액']


class ScheduleReading(ModelText):
    activity: Activity
    expenses: list[Expense]
    tip: str

    @field_validator('tip')
    @classmethod
    def concise(cls, value):
        return phrase(value, 145)

    @model_validator(mode='after')
    def possible(self):
        if len(self.expenses) > 4 or len({e.category for e in self.expenses}) != len(self.expenses):
            raise ValueError('일정의 중복 지출 항목을 확인해 주세요.')
        fixed = [e for e in self.expenses if e.basis == '명시한 금액']
        if len(fixed) > 1 or any(e.units != 1 for e in fixed):
            raise ValueError('명시된 회비는 한 번만 계산해요.')
        if self.activity == '지출 없는 일정' and self.expenses:
            raise ValueError('무료 일정에 유료 항목이 들어 있어요.')
        if not self.expenses and self.activity not in ('지출 없는 일정', '기타 일정'):
            raise ValueError('예상할 항목이 필요해요.')
        return self


class ChoiceText(ModelText):
    label: str
    receipt: str

    @field_validator('label')
    @classmethod
    def button_text(cls, value):
        return phrase(value, 42)

    @field_validator('receipt')
    @classmethod
    def result_line(cls, value):
        return phrase(value, 100)


class SceneText(ModelText):
    title: str
    body: str
    save: ChoiceText
    small: ChoiceText
    usual: ChoiceText

    @field_validator('title')
    @classmethod
    def heading(cls, value):
        return phrase(value, 48)

    @field_validator('body')
    @classmethod
    def situation(cls, value):
        return phrase(value, 180)

    @model_validator(mode='after')
    def distinct(self):
        if len({self.save.label, self.small.label, self.usual.label}) != 3:
            raise ValueError('서로 다른 세 가지 행동이 필요해요.')
        return self


class Continuation(ModelText):
    opening: str
    small: ChoiceText

    @field_validator('opening')
    @classmethod
    def short(cls, value):
        return phrase(value, 83)


class Branches(ModelText):
    save: Continuation
    small: Continuation
    usual: Continuation


class Followup(ModelText):
    scene: SceneText
    branches: Branches

    @model_validator(mode='after')
    def distinct_choices(self):
        variants = (self.branches.save, self.branches.small, self.branches.usual)
        if len({branch.small.label for branch in variants}) != 3:
            raise ValueError('앞선 행동마다 다음 선택지가 달라야 해요.')
        for branch in variants:
            if branch.small.label in (self.scene.save.label, self.scene.usual.label):
                raise ValueError('이어지는 장면의 선택이 겹쳐요.')
        return self


class StoryBatch(ModelText):
    current: SceneText
    following: Followup | None


class SavedScene(ModelText):
    scene: SceneText
    previous: str | None = None
    branches: Branches | None = None

    @model_validator(mode='after')
    def paired(self):
        if (self.previous is None) != (self.branches is None):
            raise ValueError('게임 장면의 연결 정보가 맞지 않아요.')
        if self.branches:
            Followup(scene=self.scene, branches=self.branches)
        return self
