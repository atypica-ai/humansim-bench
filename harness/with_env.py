"""Run a command with the named variables loaded from the repo's .env, without printing them.

    .venv/bin/python with_env.py ATYPICA_API_KEY MODEL_API_KEY -- .venv/bin/harbor run …

Only the variables named before `--` are loaded. `NAME:OTHER` loads the .env variable OTHER
under the name NAME, for a .env that calls it something else; values keep everything between the first
`=` and the end of the line, without surrounding quotes or a trailing `# comment`.
"""
import os
import re
import sys
from pathlib import Path

split = sys.argv.index("--")
command = sys.argv[split + 1 :]
# .env name -> the name the command sees
wanted = {(a.split(":") + [a])[1]: a.split(":")[0] for a in sys.argv[1:split]}
env_file = Path(__file__).resolve().parent.parent / ".env"  # the repository root; never committed
for line in env_file.read_text().splitlines():
    m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
    if not m or m.group(1) not in wanted:
        continue
    value = m.group(2).strip()
    quoted = re.match(r"""^(['"])(.*)\1""", value)
    value = quoted.group(2) if quoted else re.sub(r"\s+#.*$", "", value)
    os.environ[wanted[m.group(1)]] = value
missing = [n for n in wanted.values() if not os.environ.get(n)]
if missing:
    sys.exit(f"not in .env: {missing}")
os.execvp(command[0], command)
