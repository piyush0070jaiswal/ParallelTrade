# 1.4 release checks

## Market data

- A fresh download selected 24 December 2026 as the latest completed NSE day using the provider calendar. The official NSE equity report matched all 50 closing prices. The 62,473 stock candles, 1,258 index candles and 18,750 minute records matched the previous private snapshot.
- Five automated scenarios exercise regular sessions, Christmas, weekends, special opening hours, stale calendars, failed downloads, retry, cache replacement, the real WebSocket client against a local server, Protobuf parsing, fallback and reconnect. A mobile browser test checks live prices, stale data removal and a date change in an already open page.
- The WebSocket test uses generated ticks. The market was closed and no broker access token was configured. Confirm broker delivery, market-hour candle access, reconnection, token rotation and the next actual post-close transition with your own data permissions.
- Run the market update suite with `python tests/check_feed.py` after installing requirements.txt, Playwright and Chromium. The suite redirects its writes to a disposable directory. No credentials or network access to Upstox are needed for these simulated cases.


Local evidence for this candidate. These results cover a controlled workspace and disposable databases. No live orders, messages, public deployments or GitHub writes were performed.

| Area | Local result |
| --- | --- |
| Engine | 61 of 61 CTest cases passed. The six-mode differential suite matched 50 randomized sessions with 25,331 decisions and 1,322 trades. The daily tests matched 240 configurations. The robust strategy checks verified 3,000 filters. No C++ trading rules changed. |
| Private snapshot | The six strategies reconciled their ledgers against serial execution. The real snapshot covered 50 members, 62,473 daily stock candles and 18,750 intraday bars. The separate synthetic full-day preset ran 187,500 bars. |
| Accounts | Owner and role checks ran on SQLite and PostgreSQL. Tests cover used invitations, guest reload, member suspension, password changes, session revocation and invalid requests. |
| HTTPS | Chromium with an ephemeral local TLS certificate exercised email verification, sign-in, reset, the chart and the lab. A mock captured the codes. The server tests checked owner TOTP, single use, rate limits across app instances, cookies, origin checks and redacted error handling. |
| Recovery | Encrypted SQLite and PostgreSQL archives restored to fresh destinations. Checks included refusal to overwrite, key rotation, tamper detection, preserved registered users and revoked sessions. |
| Packaging | A read-only, non-root Gunicorn container with no external network reached the test PostgreSQL socket, started a guest session and completed a synthetic 50-member backtest. The image excluded the snapshot and accounts. |
| Quality | TypeScript and the frontend build passed. npm audit and pip-audit reported no known issues in the checked dependencies. Bandit returned no medium or high severity findings at medium or higher confidence after the provider allowlist was added. OpenAPI validation passed. |
| Operations | Docker Compose and Caddy configuration checks passed. Prometheus accepted its configuration and seven rules. Five Kubernetes resource types validated against 1.32 schemas. The release test used a simulated kubectl command and checked both successful and failed rollout paths. |

## Required staging checks

1. Provision DNS, a verified TLS certificate, SMTP, production secrets, PostgreSQL, durable backup storage and a monitoring receiver. Verify each integration including actual message delivery, alert receipt and a restore from offsite storage.
2. Execute the GitHub workflow on a reviewed branch when authorized. Confirm the image scan, registry permissions, real deployment, replica failover, load limits, autoscaling and rollback in your environment.
3. Verify current data entitlements, obtain required redistribution permissions, complete policy and security review and check live quote behavior during market hours. This release provides research and simulated fills only.
