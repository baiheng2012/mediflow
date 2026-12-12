"""
LLM 抽取结果的数据结构（pydantic 校验）。
这是"模型输出"和"我们的代码"之间的契约：不符合就报错，触发带反馈的重试。
注意：这里没有任何医学编码字段——编码不让 LLM 生成，由 terminology.py 查表得到。
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_SUSPECT_WORDS = ("suspected", "疑似", "考虑", "可能", "待排", "不除外")


class _Base(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)   # 自动去掉字符串首尾空白


class Symptom(_Base):
    name: str = Field(min_length=1, max_length=100)
    duration: str | None = None      # 持续时间，如 "3天"
    severity: str | None = None      # 程度，如 "剧烈"


class Diagnosis(_Base):
    name: str = Field(min_length=1, max_length=100)
    certainty: Literal["confirmed", "suspected"] = "confirmed"

    @field_validator("certainty", mode="before")
    @classmethod
    def _lenient(cls, v):
        """小模型常输出"疑似/考虑"等中文，宽松地归一化，而不是直接报错"""
        if isinstance(v, str) and any(w in v for w in _SUSPECT_WORDS):
            return "suspected"
        return "confirmed"


class Medication(_Base):
    name: str = Field(min_length=1, max_length=100)
    dosage: str | None = None        # 剂量，如 "0.5g"
    frequency: str | None = None     # 频次，如 "每日两次"
    route: str | None = None         # 途径，如 "口服"


class ExtractedObservation(_Base):
    name: str = Field(min_length=1, max_length=100)
    value: float                     # 必须是数字；"130/85" 这类会校验失败并触发重试
    unit: str | None = None


class ExtractedRecord(_Base):
    symptoms: list[Symptom] = Field(default_factory=list)
    diagnoses: list[Diagnosis] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    observations: list[ExtractedObservation] = Field(default_factory=list)

    @field_validator("symptoms", "diagnoses", "medications", "observations", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        """模型有时输出 null 而不是 []"""
        return [] if v is None else v
