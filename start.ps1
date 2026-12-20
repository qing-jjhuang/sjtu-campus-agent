Set-Location -LiteralPath $PSScriptRoot
if (Test-Path -LiteralPath '.\.venv\Scripts\python.exe') {
    .\.venv\Scripts\python.exe -X utf8 run_agent.py
} else {
    python -X utf8 run_agent.py
}
