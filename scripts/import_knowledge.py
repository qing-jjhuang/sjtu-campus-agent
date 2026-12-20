"""导入已经人工确认可使用的 JSONL；不登录或爬取水源。"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from campus_agent.config import ROOT
from campus_agent.knowledge import Knowledge, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', type=Path)
    parser.add_argument('--name', required=True, help='知识库中的文件名（不含后缀）')
    args = parser.parse_args()
    if not args.name.replace('-', '').replace('_', '').isalnum():
        raise SystemExit('名称只允许字母、数字、下划线和连字符')
    existing = Knowledge(ROOT / 'data' / 'knowledge')
    docs = [validate(json.loads(line)) for line in args.file.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    ids = [d['id'] for d in docs]
    if len(ids) != len(set(ids)) or set(ids) & {d['id'] for d in existing.documents}:
        raise SystemExit('重复 id，未导入')
    target = ROOT / 'data' / 'knowledge' / (args.name + '.jsonl')
    # x 模式保证不会覆盖用户已有资料。
    with target.open('x', encoding='utf-8') as f:
        for doc in docs:
            f.write(json.dumps(doc, ensure_ascii=False) + '\n')
    print(f'已导入 {len(docs)} 条资料；重启本地服务后生效。')


if __name__ == '__main__':
    main()
