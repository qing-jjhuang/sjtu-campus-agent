"""Import curated local notes without replacing any previously edited entries."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from campus_agent.config import ROOT
from campus_agent.store import Store


def main():
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python scripts/import_experiences.py <notes.jsonl>')
    notes = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    store = Store(ROOT / 'runtime' / 'agent.sqlite3')
    added = sum(store.save_experience(n, insert_only=True) for n in notes)
    print(f'Added {added}, preserved {len(notes)-added}, total {len(store.experiences())}')


if __name__ == '__main__':
    main()
