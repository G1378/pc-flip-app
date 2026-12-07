# PC Arbitrage Scanner (backend v0)
Setup: `cp .env.example .env`, add eBay keys, `docker compose up --build`. Docs: http://localhost:8000/docs
Tests: `cd backend && pip install -r requirements.txt && pytest`

## Native iPhone app (IPA)
GitHub → Actions → "Build iPhone app (unsigned IPA)" → Run workflow, enter your server URL.
Download the `PCScanner-ipa` artifact, unzip it, then sign and install `PCScanner.ipa` with Sideloadly or AltStore (free Apple ID, re-sign every 7 days).
The app is a shell around your server's UI, so git self-updates still apply without rebuilding.
