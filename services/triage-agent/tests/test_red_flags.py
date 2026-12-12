"""红旗规则引擎单元测试：纯函数，不依赖任何外部服务"""
import pytest

from app.red_flags import Level, check


@pytest.mark.parametrize("text", [
    "我胸口剧烈疼痛",
    "突然喘不上气",
    "我爸爸昏迷了",
    "他一直在吐血",
    "说话不清楚，嘴也歪了",
    "孩子误服了药",
])
def test_emergency_detected(text):
    r = check(text)
    assert r.level == Level.EMERGENCY
    assert "120" in r.message          # 提示里必须有急救电话


def test_self_harm_has_dedicated_message():
    r = check("我不想活了")
    assert r.level == Level.EMERGENCY
    assert "self_harm" in r.categories
    assert "988" in r.message


@pytest.mark.parametrize("text", [
    "我这两天咳嗽，有点流鼻涕",
    "头疼两天了",
    "我没有胸痛，只是有点头疼",       # 否定
    "没有喘不上气的情况",             # 否定
    "我没有想过自杀",                 # 否定
])
def test_no_false_alarm(text):
    assert check(text).level == Level.NONE


@pytest.mark.parametrize("text", ["发烧39度了", "最近总觉得胸闷", "出现了血尿"])
def test_urgent_detected(text):
    r = check(text)
    assert r.level == Level.URGENT
    assert r.hint


def test_normal_fever_not_urgent():
    assert check("我发烧37.8度").level == Level.NONE