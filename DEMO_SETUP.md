# CertiChain — populated demo edition

For an existing running installation, stop Flask only (Ctrl+C), keep Hardhat running, and copy `frontend/` and `scripts/seed_demo.py` from this ZIP into your existing project. Keep your existing `.env`, database, deployment files and virtual environment. From its root:

```powershell
.\venv\Scripts\python.exe scripts/seed_demo.py
.\venv\Scripts\python.exe backend/app.py
```

For a fresh extracted folder, run these once:

```powershell
npm ci
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\venv\Scripts\python.exe scripts/setup_env.py
```

Terminal 1: `npm run node` (keep running). Terminal 2:

```powershell
npm run deploy:local
.\venv\Scripts\python.exe scripts/seed_demo.py
.\venv\Scripts\python.exe backend/app.py
```

Open http://localhost:5000/portal.html?role=university . Northfield login: registrar@northfield.edu / demo1234. Westbridge login: registrar@westbridge.example.com / demo1234. Existing accounts retain their passwords. Student: aarav.sharma@example.com / DemoStudent@123. Admin: admin@certichain.local / password in `.env`.

The seed script creates 10 fictional student accounts, 2 universities, 10 actual on-chain certificates (8 active and 2 revoked on a fresh run), and real verification requests to populate counters. Northfield has 8 certificates; Westbridge has 2. PDFs are exported into `demo-certificates/`. QR buttons appear on each certificate card. QR links remain localhost for now. All issuance timestamps reflect actual issuance; the monthly chart is not fabricated. Re-running skips matching live records, does not reset existing accounts or revoke existing certificates, and stops if stale blockchain records are found. Use a fresh folder if your original chain was reset. Never use demo credentials in production.

The ZIP contains the data and seed program, not a pre-populated blockchain snapshot. Run the seed command to populate your own live registry. No external IPFS or testnet calls are made by this script. Syntax checks performed; full live integration not executed in the packaging environment.
