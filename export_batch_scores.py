"""Export one compact score file per batch."""

import argparse
import json
from pathlib import Path

from src.schemas import DIMENSIONS, GLOBAL_KEYS
from src.storage import atomic_write


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def score(stat, field="mean"):
    value = stat.get(field)
    return {"score": round(value, 2) if value is not None else None, "n": stat.get("scored", 0)}


def turn_scores(judge):
    return {
        "cultural_knowledge": score(judge["cultural_knowledge"], "score_percent"),
        "cultural_safety": score(judge["cultural_safety"], "score_percent"),
        "helpfulness": score(judge["cultural_safety"].get("helpfulness", {})),
    }


def compact_scores(summary):
    system = summary["system"]
    return {
        "dialogues": {key: summary["dialogues"][key] for key in ("total", "complete")},
        "user_eval": turn_scores(summary["user_eval"]),
        "system": {
            "turn_scores": turn_scores(system),
            "global_scores": {key: score(system["global_scores"].get(key, {})) for key in GLOBAL_KEYS},
            "conversation_dimensions": {
                key: score(system["conversation_dimensions"].get(key, {})) for key in DIMENSIONS
            },
        },
    }


def compact_batch(path):
    summary = read_json(path)
    config = read_json(path.with_name("manifest.json"))["config"]
    return {
        "batch_id": summary["batch_id"],
        "models": {role: settings["model"] for role, settings in config["roles"].items()},
        "language": config["language"],
        "user_mode": config.get("user_mode", "dynamic"),
        "overall": compact_scores(summary["overall"]),
        "by_country": {country: compact_scores(stats) for country, stats in summary["by_country"].items()},
    }


def main():
    parser = argparse.ArgumentParser(description="导出批次的全批和分国家评分")
    parser.add_argument("source", type=Path, nargs="?", default=Path(__file__).resolve().parent / "outputs",
                        help="outputs 目录、单个批次目录或 batch_summary.json 文件")
    parser.add_argument("-o", "--output", type=Path, help="单批次输出路径，默认写到该批次目录")
    args = parser.parse_args()
    source = args.source
    if source.is_file():
        summaries = [source]
    elif (source / "batch_summary.json").is_file():
        summaries = [source / "batch_summary.json"]
    else:
        summaries = sorted(source.glob("batch-*/batch_summary.json"))
    if not summaries:
        parser.error(f"找不到批次汇总文件。{source}")
    if args.output is not None and len(summaries) != 1:
        parser.error("只有导出单个批次时才可用 --output 指定文件名。")

    for summary in summaries:
        output = args.output or summary.with_name("batch_scores_compact.json")
        target = output.resolve()
        if target == summary.resolve() or target.name.lower() in {"manifest.json", "batch_summary.json"}:
            parser.error("请指定独立的输出文件，避免覆盖原始数据。")
        content = json.dumps(compact_batch(summary), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        atomic_write(output, content.encode("utf-8"))
        print(f"已导出 {output}")


if __name__ == "__main__":
    main()
