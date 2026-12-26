# ParallelTrade 1.4 operations

This release supports paper trading and historical research. Real brokerage orders are outside its scope. Public display of pricing requires permission from the relevant providers. Keep this distribution and the included snapshot private pending approval.

## 1. Choose the environment

- For personal use, run `python3 dashboard.py` on loopback. It uses the existing SQLite database and local sign-in. Production email and MFA settings do not apply to this mode. For a fresh checkout see [the data guide](MARKETS.md).
- For deployment, use the supplied Gunicorn image with PostgreSQL and a trusted HTTPS reverse proxy. The production database starts empty. The application never imports local users, invitations or paper positions automatically. Create a new owner in each environment. Keep staging and production separate.
- Plan a fresh, dedicated PostgreSQL database, preferably managed with point-in-time recovery, encrypted storage and private networking. Use a dedicated non-superuser that owns only this database and its public schema. Remove public schema creation rights from other users. The application creates its additive schema on first connection. Require TLS with hostname verification on remote connections. Allow Unix sockets or loopback for isolated local tests.
- Review [the policy text](POLICIES.md) with your operator and counsel, including legal entity, deletion process, retention, market-data licensing and support contact. Keep the site behind a private gateway until approved. The guest feature provides access to market data. There is no real-money execution, and no claim of regulatory approval.

## 2. Provision secrets

Use a secret manager to mount these files. For Compose the source is an ignored directory named `secrets` next to compose.yaml. Keep the directory private. Compose file-backed secrets preserve host permissions. Allow container UID 10001 to read the required app and backup files, UID 65534 to read the monitoring credentials, and restrict access to others. The app never needs the backup key or the alert webhook.

| File | Content | Consumer |
| --- | --- | --- |
| db | PostgreSQL DSN with explicit database, user, password, host, `sslmode=verify-full` and `sslrootcert=/etc/ssl/certs/ca-certificates.crt` or a mounted provider CA | web and backup |
| smtp | SMTP password for the sender | web |
| app | 32 random bytes rendered as 64 hex characters | web |
| totp | Base32 authenticator seed from `pyotp.random_base32()` | web and owner authenticator |
| metrics | Separate random 64-character hex token | web and Prometheus |
| backup | Fernet key from `cryptography.fernet.Fernet.generate_key()` | backup and recovery only |
| webhook | Private HTTPS endpoint accepting Alertmanager webhook format | Alertmanager |

Provision the owner authenticator manually by entering the shared seed into a trusted app with six digits, SHA-1 and a 30-second interval. Synchronize server time. Keep a break-glass copy in a password vault. Never put the seed in a URL, Git, logs or a dashboard download. If lost, the trusted infrastructure operator must replace the seed, revoke active owner sessions and restart both replicas. Password recovery does not remove the owner MFA requirement.

Rotate through the secret manager. Overlap old and new database credentials until every replica has restarted. Replace application and metrics keys on all consumers in the same maintenance window. Reload the lab and request fresh verification codes after rotating the application key. For backups list keys separated by whitespace with the newest first. Retain decryption keys until all dependent archives expire and a restore has passed. Restart services after updating bind-mounted files. Only the dedicated updater needs `UPSTOX_ACCESS_TOKEN_FILE`. Historical research works without it.

## 3. Deploy to a single host with Compose

Provide DNS and firewall rules for ports 80 and 443 only, plus the required outbound services. Caddy obtains certificates, redirects HTTP to HTTPS, overwrites forwarded addresses, limits uploads and balances across two app containers. Neither app, the database nor monitoring needs a public port. If you change the private subnet or proxy IP, change the PT_PROXIES allowlist too. Use a dedicated domain with no untrusted sibling applications. Ensure port 8000 is isolated from untrusted clients.

1. Create a private `market-shared` directory writable by UID 10001. Copy only the licensed `snapshot.json` from market-data into it, readable by UID 10001. Leave the SQLite database and raw cache separate. The updater mounts market-shared read-write. Both app replicas mount the same directory read-only so they see atomic replacements. Keep separate versioned archives if you need to reproduce previous sessions. Create a private `providers` directory and optionally mount a valid Upstox token as `providers/upstox` readable by UID 10001. Rotate this file when the token expires. The provider directory is visible only to the updater. Without streaming authorization the worker tries delayed one-minute candles.
2. Mount private, durable off-host backup storage at the chosen host path. UID 10001 needs write access. Enable retention and immutable copies on the storage service. Local storage alone does not cover loss of the host.
3. Create a private, ignored `.env` with the settings below. Replace the example addresses. Keep the rights setting pending until your use is authorized. Only then set it to `confirmed`. The application refuses to start with missing credentials or pending rights.

```dotenv
PT_DOMAIN=trade.example.org
PT_CONTACT=support@example.org
PT_SMTP_HOST=smtp.example.org
PT_SMTP_USER=mailer@example.org
PT_SMTP_FROM=mailer@example.org
PT_BACKUP_DIR=/mnt/paralleltrade-recovery
PT_DATA_RIGHTS=pending
PT_IMAGE=paralleltrade:1.4
```

4. Validate and build. On the first launch run these commands from the project root on the deployment host.

```sh
docker compose config -q
docker compose build app
docker compose up -d --wait
docker compose ps
docker compose exec app python -m market.owner
```

5. Open the one-time owner link privately and complete email verification and authenticator setup. The invitation expires in 24 hours or on first use. Use a test mailbox to confirm delivery, sign-in, password reset and session revocation. SMTP requires implicit TLS on port 465. The app stores a keyed digest of each eight-digit email code. It expires in ten minutes. A repeated request within a minute may be ignored.
6. Confirm HTTP redirects, certificate renewal, HSTS, owner controls, guest isolation, quote permissions and simulated trading on the actual domain. Exercise an alert with the on-call recipient's authorization. Check availability when one replica is stopped. Test restore and rollback before admitting users. Review latency under expected load. No market-hours fill is promised when live prices are unavailable.

## 4. Monitor and recover

Gunicorn runs one process per container with eight request threads. The production API emits structured logs with timestamp, request ID, status, workload and milliseconds. Application request logs exclude bodies, cookies, raw IPs, URL queries and exception messages. Configure forwarding, redaction and retention at the host. The last 500 admin events are stored separately. Restrict infrastructure logs, including proxy and database logs.

- Internal `GET /health/live` checks the process. `GET /health/ready` checks PostgreSQL, market data and both engines. A readiness failure removes a replica from rotation.
- Internal `GET /metrics` requires a bearer token. Prometheus scrapes each replica every 15 seconds. Alerts cover failed scrapes, over 2% server errors, API P99 above two seconds a backup older than 26 hours, an unavailable NSE calendar, missing prices during market hours and a late verified close. Monitor external HTTPS from an independent system as well. An outage of the entire host could silence its own alerting.
- Compose runs an encrypted backup on startup and every 24 hours. Kubernetes runs it at 01:30 UTC daily. Verify offsite replication separately. A successful write metric checks encryption round-trip, not a full database restore. Set storage lifecycle rules, review access and test restoration regularly. A daily schedule alone can lose a day of writes. Use managed database continuous archiving for tighter objectives. Backup and recovery hold the dump in memory. Size the job for several times the database size or use managed backups for larger deployments.
- The backup job needs PostgreSQL client tools at least as recent as the database server. The image includes version 17. Check PostgreSQL server and client compatibility before upgrading.

For a manual backup run `docker compose exec backup python -m market.backup save /backups`. For recovery, provision a new empty database in isolation. On a recovery host with the Python dependencies and PostgreSQL tools installed, mount the backup keys and target DSN as files. Keep the deployed database intact.

```sh
export PT_BACKUP_KEYS_FILE=/run/secrets/backup
export PT_RESTORE_URL_FILE=/run/secrets/restore-db
python -m market.backup restore /backups/SELECTED.ptbackup
```

Restore invalidates sessions, guest accounts, invitations and email codes. Verify account counts, owner sign-in with MFA, portfolios and ledger reconciliation on the isolated target. Check the snapshot version. Freeze writes during cutover, update the DB secret on every consumer and restart. Retain the old database for rollback under your retention policy. For a personal SQLite workspace, use Python 3.11+ with SQLite serialization support and cryptography, set `PT_BACKUP_KEYS_FILE` and run `python -m market.backup save backups`. Restore with `python -m market.backup restore backups/SELECTED.ptbackup --sqlite-target restored.sqlite`. The target file must be new. Validate it offline before switching.

## 5. Scale and roll back

The optional [Kubernetes manifests](../deploy/kubernetes.yaml) define web and updater Deployments, ClusterIP Service, disruption budget, CronJob and CPU autoscaler. They assume an existing private namespace, registry access, a TLS ingress or gateway and Metrics Server. Configure your gateway to replace client-supplied forwarding headers, set X-Forwarded-Proto to https, preserve Host, supply the actual single client address, block external /metrics and /health paths, and limit CSV bodies to 20 MiB. Restrict ingress to trusted proxy and monitoring sources with your cluster network policy. Configure Prometheus to scrape individual pods with the metrics token.

Create `paralleltrade-config` with PT_ORIGIN including https and no trailing slash, PT_PROXIES as a comma-separated list of trusted proxy CIDRs, PT_CONTACT, PT_SMTP_HOST, PT_SMTP_FROM, PT_SMTP_USER and PT_DATA_RIGHTS. Mount secrets `paralleltrade-app` with db, app, smtp, totp and metrics and `paralleltrade-backup` with db and backup. Provision `paralleltrade-data` as shared ReadWriteMany storage containing snapshot.json with atomic file replacement. Mount it read-only on the web pods. The single updater uses Recreate to avoid overlapping writers. For streaming, provide the optional paralleltrade-provider secret with key upstox. Provision `paralleltrade-backups` as writable off-host storage. Replace all three image placeholders with an approved immutable digest before the first apply.

The HPA targets 65% CPU, scales from 2 to 8 replicas and waits five minutes before scaling down. The shared DB serializes account writes, including owner activation. Scaling replicas mainly increases compute capacity. Test with your traffic and provision PostgreSQL connection limits for simultaneous requests and rollouts.

The [workflow](../.github/workflows/release.yml) runs checks on PRs and pushes. Publishing and deployment require a manual run on main with deploy selected. Configure the protected production environment, a least-privilege KUBE_CONFIG secret, PT_NAMESPACE variable, GHCR access and required reviewers. A failed rollout attempts to restore all three previous images. The script upgrades images in an existing namespace. Apply reviewed manifest changes separately. For manual rollback use the previous approved digest.

```sh
PT_NAMESPACE=YOUR_NAMESPACE bash deploy/release.sh 'REGISTRY/IMAGE@sha256:PREVIOUS_DIGEST'
```

For Compose record the prior immutable image digest and snapshot before upgrading. Set PT_IMAGE back to that digest and recreate app, peer, updater and backup with `docker compose up -d --no-build --wait app peer updater backup`. Verify readiness, then verify the proxy and a test account. Database restoration is a separate decision because reverting the DB can discard newer trades. Use backward-compatible schema changes and rehearse the exact upgrade on staging.

## 6. Reproduce verification

Build the C++ targets and viewer as in the README. Install `requirements.txt` with pip's `--require-hashes` and the test tools listed in the workflow. Use a disposable local PostgreSQL cluster with database creation rights, specify PT_TEST_DSN and run `python tests/check_production.py`. It creates and drops only unique test databases. The browser uses a temporary local TLS certificate and a simulated email transport. No messages are sent. For the other suites see the workflow. `tests/fixture.py` writes only to work/ci-data. CI sets PT_DATA to that directory. To exercise the real snapshot locally, leave PT_DATA unset.

Use the [OpenAPI document](openapi.json) or /openapi.json. Regenerate with `python -m market.reference > docs/openapi.json`. Browser API calls must come from the configured origin. Send X-PT with value research and JSON for market actions, or use X-ParallelTrade from the lab for CSV. Read the latest book version before paper orders to avoid duplicate fills. Rate limits per client address per minute are 180 overall, 24 auth, 5 email, 24 compute and 12 CSV uploads. Six failed credential attempts pause that username for five minutes.
