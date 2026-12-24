#!/bin/sh
# Copy the Google client from the JSON file that Google lets you download into .env, without showing the secret.
set -eu
cd "$(dirname "$0")/.."
[ -e .env ] || { echo 'Run "make setup" first.'; exit 1; }
file=${1:-}
[ -n "$file" ] || file=$(ls -t "$HOME"/Downloads/client_secret*.json 2>/dev/null | head -1)
[ -n "$file" ] && [ -f "$file" ] || { echo "No client_secret…json found in Downloads. Use: make google FILE=/path/to/file.json"; exit 1; }
python3 - "$file" <<'PY'
import json, os, re, sys

path = sys.argv[1]
env = open(".env").read()


def setting(name, default):
    found = re.search(rf"^{name}=(.*)$", env, re.M)
    return (found[1].strip().strip("\"'") if found else "") or default


data = json.load(open(path))
if "web" not in data:
    sys.exit('This is not a "Web application" client. Create a new client of that type.')
client = data["web"]
needed = setting("FRONTEND_URL", "http://localhost:3000").split(",")[0].strip().rstrip("/") + "/api/v1/google/callback"
if needed not in client.get("redirect_uris", []):
    sys.exit(f"The client is missing this authorized redirect URI:\n  {needed}\nAdd it to the client in Google Cloud, then download the JSON again.")
if not client.get("client_secret"):
    sys.exit("The file has no client secret. Add a new secret to the client and download the JSON again.")
for name, value in (("GOOGLE_CLIENT_ID", client["client_id"]), ("GOOGLE_CLIENT_SECRET", client["client_secret"])):
    if not re.fullmatch(r"[\w.\-]+", value):
        sys.exit(f"Unexpected characters in {name}.")
    line = f"{name}={value}"
    env, count = re.subn(rf"^{name}=.*$", line, env, flags=re.M)
    if not count:
        env = env.rstrip("\n") + f"\n{line}\n"
temporary = ".env.new"
with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
    out.write(env)
os.replace(temporary, ".env")
print(f"Saved the Google client from {path} in .env. You can delete that file now.")
PY
