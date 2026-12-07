#!/usr/bin/env sh
# The demo with plain commands: seal, verify, change one byte, verify again.
set -u
dir=$(mktemp -d); cd "$dir" || exit 1
printf 'Clause 7. Price adjustment at most once every 12 months.\n' > contract.txt
printf 'Can the supplier raise prices twice in the same year?\n' > prompt.txt
printf 'No. Clause 7 allows one adjustment every 12 months.\n' > answer.txt

probum init
key=$(probum key --json | python -c "import sys,json;print(json.load(sys.stdin)['key_id'])")
probum seal --model example-model --prompt prompt.txt --doc contract.txt --output answer.txt \
  --approved-by lead@example.org --policy ai-use-v1 --out receipt.json

probum verify receipt.json --prompt prompt.txt --doc contract.txt --output answer.txt --expect-key "$key"
echo "exit code: $?   (0 = verified)"

sed -i.bak 's/12 months/14 months/' contract.txt     # one byte changes
probum verify receipt.json --prompt prompt.txt --doc contract.txt --output answer.txt --expect-key "$key"
echo "exit code: $?   (1 = failed, as it should)"
