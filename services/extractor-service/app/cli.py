"""
命令行调试：不需要 Kafka、不需要 Java 服务，只需要 Ollama。
用法：
  python -m app.cli "患者男，58岁……"
  python -m app.cli -f sample.txt
"""
import argparse
import json
import logging
from datetime import datetime, timezone

from app.fhir_mapper import build_bundle
from app.llm_extractor import build_extractor


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?", help="病历文本")
    ap.add_argument("-f", "--file", help="从文件读取病历文本")
    ap.add_argument("--patient", type=int, default=3, help="患者 ID（默认 3）")
    args = ap.parse_args()

    text = open(args.file, encoding="utf-8").read() if args.file else args.text
    if not text:
        ap.error("需要提供文本或 -f 文件")

    extracted = build_extractor().extract(text)
    print("=== ① LLM 抽取结果（尚未映射编码）===")
    print(extracted.model_dump_json(indent=2))

    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    bundle, warnings = build_bundle(0, args.patient, now, extracted)
    print("\n=== ② 映射警告（被丢弃的项）===")
    print("\n".join(warnings) or "（无）")
    print("\n=== ③ FHIR Bundle ===")
    print(json.dumps(bundle, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
