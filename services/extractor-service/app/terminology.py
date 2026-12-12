"""
术语映射：把中文名称映射到标准编码（确定性查表，不使用 LLM）。

⚠️ 仅为学习演示的小词典，真实系统应对接官方术语服务（LOINC / ICD-10 / SNOMED CT），
   且编码需由临床术语专家审核。查不到的一律不编码，只保留原文文本。
"""
from dataclasses import dataclass, field

LOINC = "http://loinc.org"
ICD10 = "http://hl7.org/fhir/sid/icd-10"
UCUM = "http://unitsofmeasure.org"          # 标准计量单位体系


@dataclass(frozen=True)
class ObsDef:
    """一种可识别的观察指标"""
    code: str                    # LOINC 编码
    display: str                 # 英文标准名称
    category: str                # vital-signs（生命体征）/ laboratory（检验）/ exam（体格检查）
    ucum: str                    # 规范单位（UCUM 写法）
    aliases: tuple[str, ...]     # 中文别名；纯 ASCII 别名要求"整词相等"，中文别名"包含即可"
    low: float                   # 合理范围下限（换算到规范单位后），用来丢弃模型抽错的离谱值
    high: float
    factors: dict[str, float] = field(default_factory=dict)  # {归一化单位: 换算到规范单位的倍数}
    exclude: tuple[str, ...] = ()                            # 名称中含这些词则不匹配此指标


# 顺序很重要：靠前的优先匹配（如"空腹血糖"必须排在"血糖"之前）
OBS_DEFS: list[ObsDef] = [
    ObsDef("8480-6", "Systolic blood pressure", "vital-signs", "mm[Hg]",
           ("收缩压", "高压", "SBP"), 50, 300, {"mmhg": 1.0}),
    ObsDef("8462-4", "Diastolic blood pressure", "vital-signs", "mm[Hg]",
           ("舒张压", "低压", "DBP"), 30, 200, {"mmhg": 1.0}),
    ObsDef("8867-4", "Heart rate", "vital-signs", "/min",
           ("心率", "脉搏", "HR"), 20, 250, {"/min": 1.0}),
    ObsDef("9279-1", "Respiratory rate", "vital-signs", "/min",
           ("呼吸频率", "呼吸次数", "RR"), 4, 80, {"/min": 1.0}),
    ObsDef("8310-5", "Body temperature", "vital-signs", "Cel",
           ("体温", "腋温", "口温"), 30, 45, {"cel": 1.0}),
    ObsDef("59408-5", "Oxygen saturation by pulse oximetry", "vital-signs", "%",
           ("血氧饱和度", "血氧", "SpO2"), 50, 100, {"%": 1.0}),
    ObsDef("29463-7", "Body weight", "vital-signs", "kg",
           ("体重",), 2, 400, {"kg": 1.0, "斤": 0.5}),
    ObsDef("8302-2", "Body height", "vital-signs", "cm",
           ("身高",), 30, 250, {"cm": 1.0, "m": 100.0}),
    ObsDef("39156-5", "Body mass index", "vital-signs", "kg/m2",
           ("BMI", "体质指数"), 8, 80, {"kg/m2": 1.0}),
    ObsDef("4548-4", "Hemoglobin A1c", "laboratory", "%",
           ("糖化血红蛋白", "HbA1c", "A1c"), 3, 20, {"%": 1.0}),
    ObsDef("1558-6", "Fasting glucose [Mass/volume] in Serum or Plasma", "laboratory", "mg/dL",
           ("空腹血糖", "空腹葡萄糖", "FPG"), 20, 800, {"mg/dl": 1.0, "mmol/l": 18.016}),
    ObsDef("2339-0", "Glucose [Mass/volume] in Blood", "laboratory", "mg/dL",
           ("随机血糖", "血糖", "血葡萄糖", "葡萄糖", "GLU"), 20, 800,
           {"mg/dl": 1.0, "mmol/l": 18.016}, exclude=("餐后", "空腹", "2小时", "糖化", "尿")),
    ObsDef("18262-6", "LDL cholesterol (direct assay)", "laboratory", "mg/dL",
           ("低密度脂蛋白", "LDL", "LDL-C"), 10, 500, {"mg/dl": 1.0, "mmol/l": 38.67}),
    ObsDef("2085-9", "HDL cholesterol", "laboratory", "mg/dL",
           ("高密度脂蛋白", "HDL", "HDL-C"), 5, 200, {"mg/dl": 1.0, "mmol/l": 38.67}),
    ObsDef("2093-3", "Total cholesterol", "laboratory", "mg/dL",
           ("总胆固醇", "胆固醇", "TC", "CHOL"), 50, 600, {"mg/dl": 1.0, "mmol/l": 38.67}),
    ObsDef("2571-8", "Triglycerides", "laboratory", "mg/dL",
           ("甘油三酯", "三酰甘油", "TG"), 20, 3000, {"mg/dl": 1.0, "mmol/l": 88.57}),
    ObsDef("2160-0", "Creatinine", "laboratory", "mg/dL",
           ("肌酐", "Cr", "SCR"), 0.1, 20, {"mg/dl": 1.0, "umol/l": 1 / 88.4}),
]

# 单位别名 → 归一化写法（先转小写、去空格、μ 换成 u，再查这里）
_UNIT_ALIASES = {
    "毫米汞柱": "mmhg", "mm[hg]": "mmhg",
    "次/分": "/min", "次/分钟": "/min", "次每分": "/min", "bpm": "/min",
    "℃": "cel", "°c": "cel", "度": "cel", "摄氏度": "cel", "c": "cel",
    "公斤": "kg", "千克": "kg", "厘米": "cm",
    "毫摩尔/升": "mmol/l", "毫克/分升": "mg/dl", "微摩尔/升": "umol/l",
    "kg/m²": "kg/m2",
}


def normalize_unit(unit: str | None) -> str:
    """把各种写法的单位归一化。空字符串表示"没写单位"。"""
    if not unit:
        return ""
    u = unit.strip().lower().replace("μ", "u").replace("µ", "u").replace(" ", "")
    return _UNIT_ALIASES.get(u, u)


def find_observation(name: str) -> ObsDef | None:
    """按名称查观察指标定义，查不到返回 None（调用方会按"仅文本"处理）"""
    n = name.strip().lower()
    for d in OBS_DEFS:
        if any(x in n for x in d.exclude):
            continue
        for a in d.aliases:
            if (a.isascii() and n == a.lower()) or (not a.isascii() and a in n):
                return d
    return None


@dataclass(frozen=True)
class DxDef:
    aliases: tuple[str, ...]
    code: str
    display: str


# 顺序同样重要：更具体的写前面（"2型糖尿病"在"糖尿病"之前，"慢性胃炎"在"胃炎"之前）
DX_DEFS: list[DxDef] = [
    DxDef(("2型糖尿病", "Ⅱ型糖尿病", "二型糖尿病", "II型糖尿病"), "E11.9", "Type 2 diabetes mellitus without complications"),
    DxDef(("糖尿病",), "E14.9", "Unspecified diabetes mellitus"),
    DxDef(("高血压",), "I10", "Essential (primary) hypertension"),
    DxDef(("高脂血症", "血脂异常"), "E78.5", "Hyperlipidaemia, unspecified"),
    DxDef(("冠心病", "冠状动脉粥样硬化"), "I25.1", "Atherosclerotic heart disease"),
    DxDef(("脑梗死", "脑梗塞"), "I63.9", "Cerebral infarction, unspecified"),
    DxDef(("上呼吸道感染", "感冒"), "J06.9", "Acute upper respiratory infection, unspecified"),
    DxDef(("急性支气管炎", "支气管炎"), "J20.9", "Acute bronchitis, unspecified"),
    DxDef(("肺炎",), "J18.9", "Pneumonia, unspecified"),
    DxDef(("哮喘",), "J45.9", "Asthma, unspecified"),
    DxDef(("慢性胃炎",), "K29.5", "Unspecified chronic gastritis"),
    DxDef(("胃炎",), "K29.7", "Gastritis, unspecified"),
    DxDef(("肥胖",), "E66.9", "Obesity, unspecified"),
]


def find_diagnosis(name: str) -> DxDef | None:
    for d in DX_DEFS:
        if any(a in name for a in d.aliases):
            return d
    return None
