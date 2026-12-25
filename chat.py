import os
from pathlib import Path

from sarvamai import SarvamAI

# Load .env into the environment (stdlib only; real environment variables win).
for line in Path(__file__).with_name(".env").read_text(encoding="utf-8-sig").splitlines():
    name, sep, value = line.partition("=")
    if sep and not name.lstrip().startswith("#"):
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))

api_key = os.environ.get("SARVAM_API_KEY")
if not api_key:
    raise SystemExit("SARVAM_API_KEY is empty. Paste your key into .env first.")

client = SarvamAI(api_subscription_key=api_key)
response = client.chat.completions_v2(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Say hello in Hindi and Tamil, in one short sentence each."}],
)
print(response.choices[0].message.content)
