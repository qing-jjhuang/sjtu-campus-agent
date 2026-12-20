import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@lru_cache(maxsize=1)
def _local_key():
    path = ROOT / 'runtime' / 'chatanywhere.dpapi'
    if os.name != 'nt' or not path.is_file():
        return ''
    try:
        import win32crypt
        return win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1].decode()
    except Exception:
        return ''


def model_config():
    load_env()
    return {
        'base': 'https://api.chatanywhere.tech/v1',
        'model': os.getenv('AGENT_MODEL', 'deepseek-v4-pro'),
        'key': os.getenv('CHATANYWHERE_API_KEY') or _local_key(),
        'enabled': os.getenv('AGENT_LLM_ENABLED', 'false').lower() == 'true',
        'direct': os.getenv('AGENT_API_DIRECT', 'false').lower() == 'true',
    }
