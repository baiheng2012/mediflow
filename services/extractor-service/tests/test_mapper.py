"""映射器单元测试：纯函数，覆盖编码映射、单位换算、合理性检查、幂等 ID"""
import pytest

from app.fhir_mapper import build_bundle
from app.schema import ExtractedRecord

WHEN = "2026-12-11T10:00:00Z"


def mk(**kw) -> ExtractedRecord:
    return ExtractedRecord.model_validate(kw)


def resources(bundle, rtype):
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


def test_glucose_mmol_converted_to_mg_dl():
    bundle, warns = build_bundle(1, 3, WHEN, mk(observations=[{"name": "空腹血糖", "value": 7.8, "unit": "mmol/L"}]))
    o = resources(bundle, "Observation")[0]
    assert o["code"]["coding"][0]["code"] == "1558-6"          # 空腹血糖，而不是普通血糖
    assert o["valueQuantity"]["value"] == pytest.approx(140.52, abs=0.01)
    assert o["valueQuantity"]["unit"] == "mg/dL"
    assert warns == []


def test_postprandial_glucose_not_mapped_as_generic():
    bundle, _ = build_bundle(1, 3, WHEN, mk(observations=[{"name": "餐后2小时血糖", "value": 11.0, "unit": "mmol/L"}]))
    o = resources(bundle, "Observation")[0]
    assert "coding" not in o["code"]                            # 不确定的不编码，只留文本
    assert o["code"]["text"] == "餐后2小时血糖"


def test_blood_pressure_codes():
    bundle, _ = build_bundle(1, 3, WHEN, mk(observations=[
        {"name": "收缩压", "value": 148, "unit": "mmHg"}, {"name": "舒张压", "value": 92, "unit": "mmHg"}]))
    codes = {o["code"]["coding"][0]["code"] for o in resources(bundle, "Observation")}
    assert codes == {"8480-6", "8462-4"}


def test_unknown_unit_dropped_with_warning():
    bundle, warns = build_bundle(1, 3, WHEN, mk(observations=[{"name": "空腹血糖", "value": 7.8, "unit": "斤"}]))
    assert resources(bundle, "Observation") == [] and len(warns) == 1


def test_implausible_value_dropped():
    bundle, warns = build_bundle(1, 3, WHEN, mk(observations=[{"name": "体温", "value": 400, "unit": "℃"}]))
    assert resources(bundle, "Observation") == [] and "超出合理范围" in warns[0]


def test_diagnosis_icd10_and_certainty():
    bundle, _ = build_bundle(1, 3, WHEN, mk(diagnoses=[
        {"name": "2型糖尿病"}, {"name": "肺炎", "certainty": "suspected"}, {"name": "某某综合征"}]))
    dx = {r["code"]["text"]: r for r in resources(bundle, "Condition")}
    assert dx["2型糖尿病"]["code"]["coding"][0]["code"] == "E11.9"
    assert dx["肺炎"]["verificationStatus"]["coding"][0]["code"] == "provisional"
    assert "coding" not in dx["某某综合征"]["code"]               # 词典里没有 → 不编造编码


def test_symptom_and_medication():
    bundle, _ = build_bundle(1, 3, WHEN, mk(
        symptoms=[{"name": "咳嗽", "duration": "2天"}],
        medications=[{"name": "二甲双胍", "dosage": "0.5g", "frequency": "每日两次", "route": "口服"}]))
    sym = resources(bundle, "Condition")[0]
    assert sym["category"][0]["coding"][0]["code"] == "symptom" and "2天" in sym["note"][0]["text"]
    med = resources(bundle, "MedicationRequest")[0]
    assert med["dosageInstruction"][0]["text"] == "0.5g 每日两次 口服"


def test_all_resources_reference_correct_patient():
    bundle, _ = build_bundle(1, 42, WHEN, mk(symptoms=[{"name": "咳嗽"}],
                                             observations=[{"name": "体温", "value": 38.6, "unit": "℃"}]))
    for e in bundle["entry"]:
        assert e["resource"]["subject"]["reference"] == "Patient/42"


def test_ids_deterministic_for_idempotency():
    ex = mk(symptoms=[{"name": "咳嗽"}], observations=[{"name": "体温", "value": 38.6, "unit": "℃"}])
    b1, _ = build_bundle(7, 3, WHEN, ex)
    b2, _ = build_bundle(7, 3, WHEN, ex)
    b3, _ = build_bundle(8, 3, WHEN, ex)
    assert b1 == b2                                              # 同一病历重复处理，结果完全一致
    assert b1["entry"][0]["resource"]["id"] != b3["entry"][0]["resource"]["id"]


def test_duplicates_removed():
    bundle, _ = build_bundle(1, 3, WHEN, mk(symptoms=[{"name": "咳嗽"}, {"name": "咳嗽"}]))
    assert len(resources(bundle, "Condition")) == 1
