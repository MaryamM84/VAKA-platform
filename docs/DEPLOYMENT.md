# VAKA Platform – Production Deployment Guide

**Last updated:** December 26, 2026

## 1. Overview

VAKA is deployed on a Linux virtual machine using Docker Compose and Nginx.

The production environment consists of three main application services:

- **Database:** PostgreSQL with PostGIS
- **Backend:** Django REST API
- **Frontend:** Next.js

Docker Compose manages the application containers. Nginx runs on the host machine and acts as a reverse proxy.

GitHub Actions is used for CI/CD. It runs tests, builds and publishes Docker images, and deploys the latest application images to the VPS through a self-hosted GitHub Actions runner.

## 2. Server Environment and Access

### Server Environment

The production server runs the following software:

| Component | Verified Configuration |
|---|---|
| Operating System | Ubuntu 24.04.5 LTS |
| Docker Engine | 29.1.3 |
| Docker Compose | 2.40.3 |
| Git | 2.43.0 |
| System Timezone | Etc/UTC |
| Time Synchronization | NTP enabled and synchronized |

These versions and settings were verified on December 26, 2026.

### SSH Access

Production server administration is performed through SSH using a dedicated non-root account.

Connect using:

```bash
ssh <SSH_USER>@<SERVER_HOST>
```

The production SSH configuration enforces key-based authentication:

| SSH Setting | Configuration |
|---|---|
| Public key authentication | Enabled |
| Password authentication | Disabled |
| Keyboard-interactive authentication | Disabled |
| Direct root login | Disabled |

The administrative account uses `sudo` for privileged operations.

**Security requirements:**

- Never commit private SSH keys or server credentials to the repository.
- Store the production hostname/IP address and connection-specific information in an approved private team record.
- Do not publish private network addresses or sensitive infrastructure details in this repository.
- Keep private SSH keys securely stored on authorized administrator devices.

## 3. Production Architecture

The production environment consists of the following services:

| Service | Container | Internal Port |
|---|---|---:|
| Database | `vaka-db` | 5432 |
| Backend | `vaka-backend` | 8000 |
| Frontend | `vaka-frontend` | 3000 |

The database is accessible internally through the Docker network and is not published directly to the host.

The backend and frontend are bound to localhost:

- Backend: `127.0.0.1:8002` → container port `8000`
- Frontend: `127.0.0.1:3002` → container port `3000`

Nginx forwards incoming requests to these local ports.

### Nginx Routing

| Domain / Purpose | Nginx Port | Upstream |
|---|---:|---|
| `vaka.fpna.ir` | 3000 | `127.0.0.1:3002` |
| `api.vaka.fpna.ir` | 8000 | `127.0.0.1:8002` |
| Test route | 3001 | `127.0.0.1:3000` |
| Test route | 8001 | `127.0.0.1:8000` |

The main application domains are accessible over HTTPS.

The additional Nginx listeners on ports `3001` and `8001` are test routes. Their external dependencies and production requirements have not been fully verified. They should not be removed or repurposed without further investigation.

## 4. Docker Compose

The production environment is managed using `docker-compose.yml`.

The Compose configuration defines three services:

- `db`
- `backend`
- `frontend`

The database uses a persistent Docker volume named `postgres_data`.

The backend and frontend use Docker images published to GitHub Container Registry (GHCR).

The database image is based on PostGIS.

**Important:** Never remove the database volume when restarting or updating the application. In particular, avoid destructive commands such as:

```bash
docker compose down -v
docker volume prune
```

These commands can cause permanent data loss if the database volume is removed.

### Service Health Checks

Docker Compose includes health checks for all three services:

- **Database:** Uses `pg_isready` to verify database readiness.
- **Backend:** Sends an HTTP request to `/api/health/`.
- **Frontend:** Sends an HTTP request to the application's root page.

Health-based service dependencies are configured:

- Backend starts after the database becomes healthy.
- Frontend starts after the backend becomes healthy.

## 5. Environment Variables and Secrets

The following variable names are used by the application configuration. Their actual values must remain in private environment files.

| Variable | Purpose |
|---|---|
| `DB_PASSWORD` | Database password used by Docker Compose |
| `SECRET_KEY` | Django application secret |
| `DEBUG` | Django debug-mode configuration |
| `CSRF_TRUSTED_ORIGINS` | Trusted origins for CSRF protection |
| `AVALAI_API_KEY` | API authentication for the AvalAI provider |
| `AVALAI_BASE_URL` | AvalAI API endpoint |
| `AVALAI_MODEL` | Selected AvalAI model |
| `AVALAI_TIMEOUT_SECONDS` | API request timeout |
| `FERZZ_API_TOKEN` | Authentication token for the Ferzz integration |
| `FERZZ_SMS_CODE_FIELD` | SMS verification response field |
| `VERIFICATION_PII_ENCRYPTION_KEY` | Encryption key for verification-related personal data |
| `VERIFICATION_PII_HASH_KEY` | Hashing key for verification-related personal data |
| `WALLET_PAYMENT_GATEWAY_ADAPTER` | Payment gateway adapter configuration |
| `VAKA_ALLOW_SIMULATED_DEPOSITS` | Controls simulated deposit behavior |
| `VAKA_MEDIA_ROOT` | Application media storage location |
| `VAKA_PRICE_DATA_SOURCE` | Price data source selection |
| `VAKA_PUBLIC_MEDIA_ORIGIN` | Public media origin configuration |
| `VAKA_RUN_LIVE_PRICE_SMOKE` | Live price integration smoke-test flag |

Some variables are optional or feature-specific. Their exact values and secret material must never be included in this document.

## 6. Firewall Configuration (UFW)

The VPS firewall is managed using **UFW (Uncomplicated Firewall)**.

UFW is enabled and configured to start automatically at boot.

### Default Policies

| Setting | Configuration |
|---|---|
| Firewall status | Active |
| Enable at boot | Yes |
| Default incoming policy | Deny |
| Default outgoing policy | Allow |
| Default routed policy | Deny |
| Logging | Low |
| IPv6 support | Enabled |

### Allowed Incoming TCP Ports

The following ports are allowed for both IPv4 and IPv6:

| Port | Purpose |
|---:|---|
| 22 | SSH administration |
| 80 | HTTP |
| 443 | HTTPS |
| 3000 | Nginx frontend route |
| 8000 | Nginx backend route |

All other incoming traffic is subject to the default deny policy unless additional rules are configured.

The Nginx test listeners on ports `3001` and `8001` are not included in the verified UFW allow rules.

### Firewall Verification

Check the current firewall status and policies:

```bash
sudo ufw status verbose
```

List firewall rules with their numbers:

```bash
sudo ufw status numbered
```

Verify listening network ports:

```bash
sudo ss -lntp
```

## 7. Health Checks and Monitoring

### Check Docker Services

To check the status of all services:

```bash
docker compose ps
```

To inspect individual container health:

```bash
docker inspect --format '{{.Name}}: {{.State.Health.Status}}' vaka-db vaka-backend vaka-frontend
```

### Inspect Logs

View recent logs from all services:

```bash
docker compose logs --tail=100
```

Inspect an individual service:

```bash
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose logs --tail=100 db
```

### Validate Docker Compose

```bash
docker compose config -q
```

### Validate Nginx

```bash
sudo nginx -t
```

If validation succeeds, reload Nginx:

```bash
sudo systemctl reload nginx
```

### Verify Application Endpoints

Check the frontend locally:

```bash
curl -I http://127.0.0.1:3002/
```

Check the backend locally:

```bash
curl -i http://127.0.0.1:8002/api/health/
```

Check the public frontend:

```bash
curl -I https://vaka.fpna.ir/
```

Check the public backend:

```bash
curl -i https://api.vaka.fpna.ir/api/health/
```

A successful frontend HTTP response and a successful backend health response indicate that the corresponding services are responding.

The production frontend and backend health endpoints were verified successfully after the firewall configuration was applied.

## 8. Automated Deployment (GitHub Actions)

VAKA uses GitHub Actions for continuous integration and deployment.

The workflow is defined in:

```text
.github/workflows/deploy.yml
```

### CI/CD Pipeline

The pipeline consists of three main jobs:

1. **Test and Build**
   - Installs frontend dependencies.
   - Runs frontend linting.
   - Builds the Next.js application.
   - Installs backend dependencies.
   - Runs Django backend tests using a PostgreSQL/PostGIS test service.

2. **Publish Docker Images**
   - Runs after successful tests.
   - Builds the backend and frontend Docker images.
   - Publishes the images to GitHub Container Registry.
   - Tags images with `latest` and the corresponding commit SHA.

3. **Deploy to VPS**
   - Runs on the self-hosted runner.
   - Pulls the latest backend and frontend images.
   - Updates the application containers.
   - Verifies frontend and backend responses.

### Self-hosted Runner

The deployment job uses a self-hosted GitHub Actions runner installed on the production VPS.

The runner uses the following labels:

```text
self-hosted
Linux
X64
vaka-deploy
```

The deployment job executes:

```bash
cd /home/fpna/VAKA-platform

docker compose pull backend frontend

docker compose up -d --no-deps backend frontend
```

This updates the backend and frontend without recreating the database service.

The workflow then verifies:

- Frontend availability at `http://127.0.0.1:3002/`
- Backend availability at `http://127.0.0.1:8002/api/profile/me/`

The backend verification accepts HTTP `200` or `401`, since an unauthenticated request may correctly return `401`.

### Deployment Notes

- Publishing Docker images requires successful completion of the test job.
- Automatic publishing and deployment are restricted to pushes to `main` or manual workflow dispatch.
- Pull requests targeting `main` run the test job but do not deploy production.
- The deployment job updates the backend and frontend only; it does not recreate the database.

The self-hosted runner connection and deployment workflow were restored and verified through successful workflow reruns.

## 9. Safe Restart Operations

To restart all application services:

```bash
docker compose restart
```

To restart an individual service:

```bash
docker compose restart backend
```

After restarting, verify the service status:

```bash
docker compose ps
```

Avoid destructive Docker commands, especially commands that remove volumes.

For normal application updates, use the established CI/CD deployment workflow rather than manually rebuilding or replacing production containers.

## 10. Nginx Management

Nginx runs on the host machine and forwards incoming requests to the Docker-published localhost ports.

Before applying an Nginx configuration change, validate the configuration:

```bash
sudo nginx -t
```

If validation succeeds:

```bash
sudo systemctl reload nginx
```

Do not remove the test listeners on ports `3001` and `8001` until their dependencies and requirements have been verified.

## 11. Security Considerations

The following production security measures are currently configured:

- Environment files are kept outside the public repository.
- The database is not directly published to the host network.
- Backend and frontend Docker ports are bound to localhost.
- UFW is enabled with a default deny incoming policy.
- Only the verified required incoming TCP ports are allowed.
- Nginx handles incoming application traffic.
- HTTPS endpoints are available for the frontend and backend domains.
- Docker health checks are configured for all three services.

Additional security work must be tracked separately. In particular:

- The need for additional firewall restrictions should be reviewed against actual network and Nginx requirements.
- The test listeners on ports `3001` and `8001` require further review.
- Secrets and database backups must remain protected and must never be published.

## 12. Backup and Recovery

The database uses persistent Docker storage through the `postgres_data` volume.

Persistent storage protects database files across normal container restarts, but it is not a substitute for independent backups.

Database backup files have been created and retained on the VPS. However, a fully automated backup schedule, off-server backup retention policy, and a tested database restoration procedure should be established separately.

Recommended requirements:

- Create regular PostgreSQL backups.
- Store backups separately from the production database volume.
- Protect backup files because they contain real user data.
- Restrict access to backup files.
- Periodically verify backup integrity.
- Perform a restoration test in a separate environment before relying on the backup process.

**Important:** Do not delete the `postgres_data` volume or existing database backups during routine deployment or cleanup.

## 13. Current Deployment Status and Limitations

The production environment has been verified with the following components:

| Component | Status |
|---|---|
| Docker Compose services | Running |
| PostgreSQL/PostGIS | Healthy |
| Django backend | Healthy |
| Next.js frontend | Healthy |
| Nginx | Active; configuration validated |
| Frontend domain | HTTPS response verified |
| Backend health endpoint | HTTPS response verified |
| UFW firewall | Active |
| GitHub Actions self-hosted runner | Connected |
| CI/CD deployment workflow | Successful |

The production environment currently runs on a single Linux virtual machine.

The following items remain outside the scope of verified completion:

- A separate staging environment.
- Automated and off-server database backup retention.
- A tested database recovery procedure.
- Independent verification of the Nginx test routes and their external dependencies.

This document describes the verified production deployment configuration as of December 26, 2026. It should be updated whenever the infrastructure, firewall rules, deployment workflow, or application architecture changes.
