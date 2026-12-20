"""Protect a ChatAnywhere key for the current Windows user."""
from getpass import getpass
from pathlib import Path
import sys
import win32crypt

root = Path(__file__).resolve().parents[1]
runtime = root / 'runtime'
runtime.mkdir(exist_ok=True)


def protect(path, raw):
    encrypted = win32crypt.CryptProtectData(raw, 'Campus Agent', None, None, None, 1)
    if win32crypt.CryptUnprotectData(encrypted, None, None, None, 1)[1] != raw:
        raise RuntimeError('Could not verify local key store')
    temp = path.with_suffix('.tmp')
    temp.write_bytes(encrypted)
    temp.replace(path)


if __name__ == '__main__':
    staged = runtime / 'chatanywhere.key'
    use_file = '--staged' in sys.argv
    key = staged.read_text().strip() if use_file else getpass('ChatAnywhere API key: ').strip()
    if not key.startswith('sk-') or len(key) < 20:
        raise SystemExit('Invalid key format')
    protect(runtime / 'chatanywhere.dpapi', key.encode())
    if use_file:
        staged.unlink()
    config = root / '.env'
    if config.is_file() and 'AGENT_API_KEY=' in config.read_text(encoding='utf-8-sig'):
        protect(runtime / 'previous-config.dpapi', config.read_bytes())
        config.write_text('AGENT_MODEL=deepseek-v4-pro\nAGENT_LLM_ENABLED=true\nAGENT_API_DIRECT=true\nAGENT_PORT=8765\n', encoding='utf-8')
    print('ChatAnywhere key protected for this Windows user.')
