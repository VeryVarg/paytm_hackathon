#!/bin/sh
# Writes the worker's settings to /run/kirana/worker.env (RAM, mode 600) from Systems Manager Parameter Store.
# Run by systemd as root before every start (see kirana-worker.service). Needs the instance role to allow
# ssm:GetParametersByPath on /kirana/*. Prints only the NAMES it wrote, never a value.
#
# Parameter /kirana/DATABASE_URL becomes the variable DATABASE_URL, and so on.
set -eu

PARAM_PATH=${KIRANA_PARAM_PATH:-/kirana}
OUT=/run/kirana/worker.env
umask 077
mkdir -p /run/kirana

TMP=$(mktemp /run/kirana/.worker.env.XXXXXX)
trap 'rm -f "$TMP"' EXIT

# The region comes from the instance itself (IMDSv2: ask for a short-lived token first), so nothing is hard-coded.
if [ -z "${AWS_DEFAULT_REGION:-}" ]; then
  token=$(curl -sS --max-time 5 -X PUT http://169.254.169.254/latest/api/token \
    -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
  AWS_DEFAULT_REGION=$(curl -sS --max-time 5 -H "X-aws-ec2-metadata-token: $token" \
    http://169.254.169.254/latest/meta-data/placement/region)
  export AWS_DEFAULT_REGION
fi

aws ssm get-parameters-by-path --path "$PARAM_PATH" --with-decryption --recursive --output json \
  | python3 -c '
import json, sys
prefix = sys.argv[1].rstrip("/") + "/"
params = json.load(sys.stdin)["Parameters"]
if not params:
    sys.exit("no parameters found under " + prefix)
for p in sorted(params, key=lambda p: p["Name"]):
    name = p["Name"][len(prefix):]
    # systemd EnvironmentFile: double quotes, with backslash and double quote escaped; no $ expansion happens here
    value = p["Value"].replace("\\", "\\\\").replace("\"", "\\\"")
    print(name + "=\"" + value + "\"")
    print("wrote " + name, file=sys.stderr)
' "$PARAM_PATH" > "$TMP"

chmod 600 "$TMP"
mv "$TMP" "$OUT"
trap - EXIT
