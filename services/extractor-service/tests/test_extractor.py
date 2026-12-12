"""抽取器与 worker 流程测试：使用假 LLM，不需要 Ollama 和 Kafka"""
import pytest

from app.llm_extractor import ExtractionError, LLMExtractor, parse_json_loosely
from app.worker import process_event

GOOD = '{"symptoms":[{"name":"咳嗽","duration":"2天","severity":null}],"diagnoses":[],"medications":[],"observations":[{"name":"体温","value":38.6,"unit":"℃"}]}'


class FakeLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = 0

    def complete_json(self, messages):
        self.calls += 1
        return self.outputs.pop(0)


def test_parse_code_fence():
    assert parse_json_loosely("```json\n" + GOOD + "\n```")["symptoms"][0]["name"] == "咳嗽"


def test_parse_with_surrounding_text():
    assert "symptoms" in parse_json_loosely("好的，结果如下：" + GOOD + " 以上。")


def test_extract_ok():
    ex = LLMExtractor(FakeLLM([GOOD])).extract("咳嗽两天，体温38.6℃")
    assert ex.symptoms[0].name == "咳嗽" and ex.observations[0].value == 38.6


def test_retry_with_feedback_then_success():
    llm = FakeLLM(["这不是JSON", GOOD])
    ex = LLMExtractor(llm).extract("咳嗽")
    assert llm.calls == 2 and ex.symptoms


def test_string_value_that_is_not_number_triggers_retry():
    bad = '{"observations":[{"name":"血压","value":"130/85","unit":"mmHg"}]}'
    llm = FakeLLM([bad, GOOD])
    LLMExtractor(llm).extract("x")
    assert llm.calls == 2


def test_fail_after_max_attempts():
    with pytest.raises(ExtractionError):
        LLMExtractor(FakeLLM(["x", "y"])).extract("咳嗽")


def test_null_lists_tolerated():
    ex = LLMExtractor(FakeLLM(['{"symptoms":null,"diagnoses":null}'])).extract("x")
    assert ex.symptoms == [] and ex.diagnoses == []


def test_process_event_builds_bundle():
    event = {"recordId": 9, "patientId": 3, "recordedAt": "2026-12-11T10:00:00Z", "text": "咳嗽两天"}
    out = process_event(event, LLMExtractor(FakeLLM([GOOD])))
    assert out["status"] == "OK" and out["recordId"] == 9
    assert len(out["bundle"]["entry"]) == 2                      # 1 个症状 + 1 个体温


def test_process_event_rejects_empty_text():
    event = {"recordId": 9, "patientId": 3, "recordedAt": "2026-12-11T10:00:00Z", "text": "  "}
    with pytest.raises(ValueError):
        process_event(event, LLMExtractor(FakeLLM([])))
