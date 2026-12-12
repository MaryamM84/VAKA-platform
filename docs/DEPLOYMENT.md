# VAKA Platform – Deployment Guide

## 1. Overview

VAKA is deployed on a Linux virtual machine using Docker Compose and Nginx.

The production environment consists of three main services:

- **Database:** PostgreSQL with PostGIS
- **Backend:** Django REST API
- **Frontend:** Next.js

Docker Compose manages the application containers, while Nginx acts as a reverse proxy.

## 2. Production Architecture

The production environment contains the following services:

| Service | Container | Internal Port |
|---|---|---:|
| Database | `vaka-db` | 5432 |
| Backend | `vaka-backend` | 8000 |
| Frontend | `vaka-frontend` | 3000 |

The database is accessible internally through the Docker network and is not published directly to the host.

The backend and frontend are published on localhost:

- Backend: `127.0.0.1:8002` → container port `8000`
- Frontend: `127.0.0.1:3002` → container port `3000`

Nginx forwards incoming requests to these local ports.

### Nginx Routing

| Domain | Nginx Port | Upstream |
|---|---:|---|
| `vaka.fpna.ir` | 3000 | `127.0.0.1:3002` |
| `api.vaka.fpna.ir` | 8000 | `127.0.0.1:8002` |

Additional Nginx listeners on ports `3001` and `8001` are configured as test routes. Their external dependencies have not yet been verified, so they should not be removed without further investigation.

## 3. Docker Compose

The production environment is managed using `docker-compose.yml`.

The Compose configuration defines three services:

- `db`
- `backend`
- `frontend`

The database uses a persistent Docker volume named `postgres_data`.

**Important:** Never remove the database volume when restarting or updating the application.

## 4. Environment Variables

Sensitive configuration is stored in environment files and must not be committed to Git.

The production environment uses:

- Root `.env` for Docker Compose variables, including database configuration.
- `backend/.env` for backend application settings.

These files must remain private and must not be included in commits, logs, screenshots, or documentation.

Never store actual passwords, tokens, encryption keys, or secret values in this guide.

## 5. Health Checks

Docker Compose includes health checks for all three services.

### Database

The database health check uses `pg_isready` to verify database readiness.

### Backend

The backend health check sends a request to:

`GET /api/health/`

A successful response indicates that the Django application is responding.

### Frontend

The frontend health check sends an HTTP request to the application's root page.

### Service Dependencies

Docker Compose uses health-based dependencies:

- Backend starts after the database becomes healthy.
- Frontend starts after the backend becomes healthy.

## 6. Monitoring and Verification

To check the status of all services:

```bash
docker compose ps
```

To inspect health check results:

```bash
docker inspect --format '{{.Name}}: {{.State.Health.Status}}' vaka-db vaka-backend vaka-frontend
```

To view service logs:

```bash
docker compose logs --tail=100
```

To inspect a specific service:

```bash
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose logs --tail=100 db
```

To validate the Compose configuration:

```bash
docker compose config -q
```

To validate Nginx configuration:

```bash
sudo nginx -t
```

## 7. Safe Restart Operations

To restart the application services:

```bash
docker compose restart
```

To restart an individual service:

```bash
docker compose restart backend
```

After restarting, verify the health status:

```bash
docker compose ps
```

Avoid destructive Docker commands, especially commands that remove volumes.

## 8. Nginx Management

Nginx is responsible for forwarding incoming requests to the application containers.

Before reloading Nginx after a configuration change, validate its configuration:

```bash
sudo nginx -t
```

If validation succeeds:

```bash
sudo systemctl reload nginx
```

## 9. Security Considerations

- Environment files must not be committed to the repository.
- The database must not be exposed directly to public network interfaces.
- Backend and frontend Docker ports are bound to localhost.
- Firewall restrictions require verification against the server's actual network access requirements.
- Nginx test listeners must not be disabled until their dependencies are verified.
- Encryption and hashing keys must be managed carefully because changing them can affect access to existing user data.

## 10. Backup and Recovery

The database uses persistent Docker storage.

However, persistent storage alone is not a backup.

A documented and tested database backup and recovery procedure is still required. Database backups should be stored separately from the production container and must be protected because they contain real user data.

## 11. Deployment Notes

The production environment currently runs on a single Linux virtual machine.

Staging deployment and additional firewall restrictions are not covered by this guide because they have not yet been fully established and verified.

This document describes the current production deployment configuration and should be updated whenever the infrastructure changes.