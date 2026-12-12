"""
把抽取结果映射成 FHIR R4 Bundle（普通 dict，之后序列化成 JSON）。

映射关系：
  症状   → Condition（category 为本项目自定义的 symptom，仅文本）
  诊断   → Condition（category=diagnosis，能匹配则带 ICD-10；"疑似"→ verificationStatus=provisional）
  用药   → MedicationRequest（药名为文本，剂量写进 dosageInstruction.text）
  检查值 → Observation（能匹配则带 LOINC + UCUM 单位，已换算为规范单位）

两个质量保证：
  1) 资源 ID 用 UUIDv5（由 recordId+类型+序号确定）：同一病历重复处理得到相同 ID → 幂等
  2) 单位未知、数值超出合理范围的观察项会被丢弃，并写入 warnings，而不是污染数据
"""
import uuid

from app.schema import ExtractedRecord
from app.terminology import (ICD10, LOINC, UCUM, find_diagnosis, find_observation,
                             normalize_unit)

# 固定的命名空间，用于生成确定性 UUID（不要改，改了所有历史 ID 都变）
_NS = uuid.UUID("6f1c2a3e-0b1d-4c5e-8f70-3a9d2b4c5e61")
_KIND_SYSTEM = "http://mediflow.example.org/CodeSystem/condition-kind"
_OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"
_COND_CAT = "http://terminology.hl7.org/CodeSystem/condition-category"
_COND_CLIN = "http://terminology.hl7.org/CodeSystem/condition-clinical"
_COND_VER = "http://terminology.hl7.org/CodeSystem/condition-ver-status"


def _rid(record_id: int, kind: str, idx: int) -> str:
    """确定性资源 ID：相同输入永远得到相同 UUID"""
    return str(uuid.uuid5(_NS, f"{record_id}:{kind}:{idx}"))


def _condition(rid, subject, when, name, kind, icd=None, certainty=None, note=None) -> dict:
    cats = [{"system": _KIND_SYSTEM, "code": kind}]       # 注意：本项目自定义 category 必须排第一，Java 侧读取第一个
    if kind == "diagnosis":
        cats.append({"system": _COND_CAT, "code": "encounter-diagnosis"})
    code: dict = {"text": name}
    if icd:
        code["coding"] = [{"system": ICD10, "code": icd.code, "display": icd.display}]
    res = {
        "resourceType": "Condition", "id": rid,
        "clinicalStatus": {"coding": [{"system": _COND_CLIN, "code": "active"}]},
        "category": [{"coding": cats}],
        "code": code, "subject": subject, "recordedDate": when,
    }
    if certainty:
        res["verificationStatus"] = {"coding": [{"system": _COND_VER, "code": certainty}]}
    if note:
        res["note"] = [{"text": note}]
    return res


def build_bundle(record_id: int, patient_id: int, recorded_at: str,
                 ex: ExtractedRecord) -> tuple[dict, list[str]]:
    """
    返回 (FHIR Bundle 字典, 警告列表)。
    recorded_at：病历记录时间（ISO-8601 字符串，原样写入各资源的时间字段）
    """
    subject = {"reference": f"Patient/{patient_id}"}
    entries: list[dict] = []
    warnings: list[str] = []
    seen: set = set()          # 去重：模型有时会重复输出同一项

    def add(res: dict) -> None:
        entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

    # ---- 症状 ----
    for i, s in enumerate(ex.symptoms):
        if ("sym", s.name) in seen:
            continue
        seen.add(("sym", s.name))
        parts = [f"持续时间：{s.duration}" if s.duration else "", f"程度：{s.severity}" if s.severity else ""]
        note = "；".join(p for p in parts if p) or None
        add(_condition(_rid(record_id, "symptom", i), subject, recorded_at, s.name, "symptom", note=note))

    # ---- 诊断 ----
    for i, d in enumerate(ex.diagnoses):
        if ("dx", d.name) in seen:
            continue
        seen.add(("dx", d.name))
        icd = find_diagnosis(d.name)
        certainty = "provisional" if d.certainty == "suspected" else "confirmed"
        add(_condition(_rid(record_id, "diagnosis", i), subject, recorded_at, d.name, "diagnosis",
                       icd=icd, certainty=certainty))

    # ---- 用药 ----
    for i, m in enumerate(ex.medications):
        key = ("med", m.name, m.dosage, m.frequency)
        if key in seen:
            continue
        seen.add(key)
        res = {
            "resourceType": "MedicationRequest", "id": _rid(record_id, "medication", i),
            "status": "active", "intent": "order",
            "medicationCodeableConcept": {"text": m.name},
            "subject": subject, "authoredOn": recorded_at,
        }
        dose_text = " ".join(p for p in (m.dosage, m.frequency, m.route) if p)
        if dose_text:
            res["dosageInstruction"] = [{"text": dose_text}]
        add(res)

    # ---- 观察指标 ----
    for i, o in enumerate(ex.observations):
        d = find_observation(o.name)
        if d is not None:
            nu = normalize_unit(o.unit)
            if nu == "":
                factor = 1.0                              # 没写单位：假定就是规范单位
            elif nu in d.factors:
                factor = d.factors[nu]
            else:
                warnings.append(f"丢弃「{o.name}」：无法识别的单位 {o.unit!r}")
                continue
            value = round(o.value * factor, 2)
            if not (d.low <= value <= d.high):
                warnings.append(f"丢弃「{o.name}」：数值 {value}{d.ucum} 超出合理范围 [{d.low}, {d.high}]")
                continue
            key = ("obs", d.code, value)
            if key in seen:
                continue
            seen.add(key)
            res = {
                "resourceType": "Observation", "id": _rid(record_id, "observation", i), "status": "final",
                "category": [{"coding": [{"system": _OBS_CAT, "code": d.category}]}],
                "code": {"coding": [{"system": LOINC, "code": d.code, "display": d.display}], "text": o.name},
                "subject": subject, "effectiveDateTime": recorded_at,
                "valueQuantity": {"value": value, "unit": d.ucum, "system": UCUM, "code": d.ucum},
            }
        else:
            # 词典里没有的指标：只保留文本和原始数值，不编造编码
            key = ("obs", o.name, o.value)
            if key in seen:
                continue
            seen.add(key)
            q = {"value": o.value}
            if o.unit:
                q["unit"] = o.unit
            res = {
                "resourceType": "Observation", "id": _rid(record_id, "observation", i), "status": "final",
                "category": [{"coding": [{"system": _OBS_CAT, "code": "exam"}]}],
                "code": {"text": o.name},
                "subject": subject, "effectiveDateTime": recorded_at, "valueQuantity": q,
            }
        add(res)

    return {"resourceType": "Bundle", "type": "collection", "entry": entries}, warnings
