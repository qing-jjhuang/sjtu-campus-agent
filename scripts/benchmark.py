"""Measure offline Agent.chat, one independent session per held-out query."""
import csv, math, os, platform, statistics, sys, tempfile, time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["AGENT_LLM_ENABLED"] = "false"
from campus_agent.agent import Agent
from campus_agent.knowledge import Knowledge
from campus_agent.store import Store
from campus_agent.retrieval import engine, ENCODER, RERANKER


def main():
    with (ROOT / "data/nlp_holdout.tsv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    with tempfile.TemporaryDirectory() as work:
        agent = Agent(Knowledge(ROOT / "data/knowledge"), Store(Path(work) / "temp.db"),
                      lambda: datetime.fromisoformat("2026-12-17T12:00:00+08:00"))
        agent.chat("warm", "通核在海选时最多能选几门？", {"cohort":"2025"}, offline=True)
        for name in (ENCODER, RERANKER):
            engine(name)
        ms = []
        for i, row in enumerate(rows):
            start = time.perf_counter()
            result = agent.chat(str(i), row["问题"], {"cohort":"2025"}, offline=True)
            ms.append((time.perf_counter() - start) * 1000)
            if "fallback" in str(result["nlp"]):
                raise RuntimeError("Model fallback")
    lines = ["# 离线响应时间", "", f"{platform.system()} {platform.release()} / {platform.machine()} / Python {platform.python_version()} / ONNX Runtime CPU",
             "", f"预热 1 次后，依次运行 {len(ms)} 道留出题，每题新会话。计时范围为 Agent.chat，含本地存储，不含服务启动、浏览器渲染或联网生成。",
             "", f"中位数 {statistics.median(ms):.1f} ms，P95 {sorted(ms)[math.ceil(.95*len(ms))-1]:.1f} ms（最近秩法），均值 {statistics.mean(ms):.1f} ms。",
             "", "| 题序 | 时间 (ms) |", "|---:|---:|"]
    print("\n".join(lines[:8]))
    lines.extend(f"| {i} | {val:.1f} |" for i,val in enumerate(ms,1))
    (ROOT / "output").mkdir(exist_ok=True)
    (ROOT / "output/latency.md").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
