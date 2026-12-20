"""Run a single public question through the configured ChatAnywhere model."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from campus_agent.config import ROOT, model_config
from campus_agent.knowledge import Knowledge
from campus_agent.llm import generate

if __name__ == '__main__':
    cfg = model_config()
    if not cfg['key']:
        raise SystemExit('No ChatAnywhere key configured')
    q = '通选课能申请缓考吗？请用一句话回答并标注来源。'
    evidence, _ = Knowledge(ROOT / 'data' / 'knowledge').search(q, {})
    try:
        answer, usage = generate(cfg, q, {}, evidence, {})
    except (RuntimeError, ValueError) as err:
        raise SystemExit(str(err))
    print(cfg['model'], answer[:360], usage.get('total_tokens'))
