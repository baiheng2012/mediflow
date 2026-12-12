"""
红标症状规则引擎：在调用 LLM 之前，用确定性的规则识别危急症状。

为什么不交给 LLM 判断？
  LLM 有概率漏判、误判，且不可复现、不可测试。危及生命的场景必须有"不依赖模型"的兜底。
  规则引擎：快（微秒级）、可测试、可审计、LLM 宕机时仍然有效。

设计原则：宁可多报，不可漏报（过度提醒只是多一句话，漏报可能出人命）。
局限（README 里要如实写）：正则只能覆盖常见说法，不能理解复杂语境，
  这演示项目，真实系统需要临床专家审核规则。
"""
import re
from dataclasses import dataclass, field
from enum import Enum


class Level(str, Enum):
    NONE = "none"            # 未命中
    URGENT = "urgent"        # 较重症状：继续对话，但提示 LLM 建议尽快就医
    EMERGENCY = "emergency"  # 危急：立即终止分诊流程，提示拨打急救电话


@dataclass(frozen=True)
class Rule:
    category: str          # 规则类别标识，便于日志和统计
    label: str             # 展示给用户的中文名称
    pattern: re.Pattern    # 匹配用的正则


def _rule(category: str, label: str, *patterns: str) -> Rule:
    """把多个正则用 | 合并成一个，构造规则"""
    return Rule(category, label, re.compile("|".join(patterns)))


# ---------------- 危急规则 ----------------
EMERGENCY_RULES = [
    _rule("chest_pain", "胸痛/胸部压迫感",
          r"胸[口部]?(?:剧烈|突然|持续|阵发性?|压榨样?|憋闷|发紧|绞)?的?(?:疼|痛)",
          r"(?:心前区|胸骨后).{0,3}(?:疼|痛|压)",
          r"压榨(?:感|样)"),
    _rule("breathing", "呼吸困难",
          r"呼吸困难|喘不(?:上|过)气|喘不过来|无法呼吸|不能呼吸|透不过气|窒息|憋得慌"),
    _rule("stroke", "疑似脑卒中表现",
          r"口角歪斜|嘴歪|言语不清|说话不清|说不出话",
          r"(?:一侧|半边|单侧)(?:身体|肢体|脸|面部|手|脚|腿)?(?:无力|麻木|发麻|瘫)",
          r"突然(?:看不清|失明|看不见)",
          r"(?:雷击样|爆炸样|突发剧烈|突然剧烈)头(?:疼|痛)"),
    _rule("consciousness", "意识障碍/抽搐",
          r"昏迷|昏倒|晕倒|晕厥|意识(?:不清|丧失|模糊)|失去意识|叫不醒|抽搐|癫痫发作|口吐白沫"),
    _rule("bleeding", "严重出血",
          r"大出血|吐血|呕血|咯血|咳血|血流不止|止不住血|大量(?:出血|流血)|呕吐.{0,4}血"),
    _rule("poisoning", "中毒/药物过量",
          r"服毒|误服|误食|中毒|过量服(?:用|药)|吞了.{0,6}药|一氧化碳"),
    _rule("anaphylaxis", "严重过敏反应",
          r"过敏性休克|喉(?:咙|头)(?:肿|水肿|发紧)|嘴唇(?:肿|发紫)|口唇发紫|面色(?:发紫|青紫)"),
    _rule("self_harm", "自伤/自杀风险",
          r"自杀|轻生|不想活|想死|自残|割腕|结束(?:自己的)?生命|活不下去"),
]

# ---------------- 较重症状规则 ----------------
URGENT_RULES = [
    _rule("high_fever", "高热",
          r"高烧|高热|(?:39|4[0-2])(?:\.\d)?\s*(?:度|℃|°)"),
    _rule("severe_pain", "剧烈疼痛",
          r"剧烈腹痛|腹痛难忍|痛得受不了|疼得受不了|剧痛"),
    _rule("chest_discomfort", "胸闷/心悸", r"胸闷|心悸|心慌"),
    _rule("gi_bleed_urine", "黑便/血尿", r"黑便|血尿|便血"),
    _rule("trauma", "外伤", r"骨折|严重外伤|严重烫伤|摔伤"),
    _rule("persistent_vomit", "持续呕吐/腹泻", r"持续(?:呕吐|腹泻)|一直(?:呕吐|拉肚子)"),
]

# 否定词：出现在症状词"紧挨着的前面"时，认为用户在否认该症状（如"没有胸痛"）
# 只看匹配位置之前 6 个字符，且否定词必须在末尾，避免"没吃饭，胸痛"这类被误判为否定
_NEGATION = re.compile(
    r"(?:没有|没|无|并无|未|不是|不会|不|否认|排除)(?:明显|任何|想过|考虑过|出现|发生|有)?\s*$"
)

EMERGENCY_MESSAGE = (
    "⚠️ 您描述的情况（{labels}）可能属于急危重症，不适合在线分诊。\n\n"
    "请立即：\n"
    "1. 拨打急救电话（中国大陆 120；北美 911）\n"
    "2. 请家人或他人陪同，不要独自前往，也不要自行驾车\n"
    "3. 等待救援期间保持冷静，如实向急救人员描述症状\n\n"
    "本系统仅为学习演示，不能替代急救。"
)

SELF_HARM_MESSAGE = (
    "我很担心您现在的状态，谢谢您愿意说出来。您不需要一个人承受这些。\n\n"
    "请现在就联系身边信任的人，请他们陪在您身边；也可以拨打当地的心理危机热线"
    "（北美可拨 988，中国大陆可拨 120 获取紧急帮助）。"
    "如果您已经有伤害自己的行动或具体计划，请立即拨打急救电话。"
)

URGENT_HINT = "用户提到的症状可能较为严重。请在回复中明确建议尽快就医（必要时前往急诊），然后再继续协助。"


@dataclass
class RedFlagResult:
    level: Level = Level.NONE
    categories: list[str] = field(default_factory=list)  # 命中的规则类别
    message: str = ""   # EMERGENCY 时直接展示给用户的文本
    hint: str = ""      # URGENT 时注入给 LLM 的额外提示


def _negated(text: str, start: int) -> bool:
    """判断从 start 开始的匹配是否被前面的否定词否定"""
    return bool(_NEGATION.search(text[max(0, start - 6):start]))


def _scan(text: str, rules: list[Rule]) -> list[Rule]:
    """返回命中的规则（每条规则至少有一处未被否定的匹配才算命中）"""
    hits = []
    for rule in rules:
        for m in rule.pattern.finditer(text):
            if not _negated(text, m.start()):
                hits.append(rule)
                break
    return hits


def check(text: str) -> RedFlagResult:
    """
    检查一条用户消息。优先级：EMERGENCY > URGENT > NONE。
    只检查当前这一条消息（更早的消息在当时已经检查过）。
    """
    emergency_hits = _scan(text, EMERGENCY_RULES)
    if emergency_hits:
        parts = []
        medical = [r for r in emergency_hits if r.category != "self_harm"]
        if medical:
            parts.append(EMERGENCY_MESSAGE.format(labels="、".join(r.label for r in medical)))
        if any(r.category == "self_harm" for r in emergency_hits):
            parts.append(SELF_HARM_MESSAGE)
        return RedFlagResult(Level.EMERGENCY, [r.category for r in emergency_hits],
                             message="\n\n".join(parts))

    urgent_hits = _scan(text, URGENT_RULES)
    if urgent_hits:
        return RedFlagResult(Level.URGENT, [r.category for r in urgent_hits], hint=URGENT_HINT)

    return RedFlagResult()