#!/usr/bin/env bash
# One command for local development:
#   bash scripts/dev.sh
# Starts a local blockchain, deploys the contract, creates a demo university, runs the app.
# Open http://localhost:5000   (demo login: registrar@northfield.edu / demo1234)
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-python3}

if [ ! -f .env ]; then
  cp .env.example .env
  for var in JWT_SECRET KEY_ENCRYPTION_SECRET; do
    secret=$($PY -c "import secrets; print(secrets.token_hex(32))")
    sed -i.bak "s/^$var=.*/$var=$secret/" .env && rm -f .env.bak
  done
  echo "Created .env with fresh secrets."
fi

cleanup() { [ -n "${NODE_PID:-}" ] && kill "$NODE_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "Starting local blockchain..."
npx hardhat node > /tmp/certichain-node.log 2>&1 &
NODE_PID=$!
for _ in $(seq 1 40); do
  curl -s -o /dev/null -X POST -H 'content-type: application/json' \
    --data '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' http://127.0.0.1:8545 && break
  sleep 0.5
done

echo "Deploying contract..."
npx hardhat run scripts/deploy.js --network localhost

# A fresh chain forgets old accounts' whitelisting, so rebuild the demo university each run.
rm -f backend/data/certichain.db
$PY scripts/seed_university.py --name "Northfield Institute" \
  --email registrar@northfield.edu --password demo1234

echo
echo "Ready: http://localhost:5000"
echo "University login: registrar@northfield.edu / demo1234"
$PY backend/app.py
