# VAKA Nginx Configuration

This directory contains the Nginx configuration used by the VAKA production server.

## Architecture

Nginx runs directly on the host server, outside Docker Compose.

It forwards requests to the application containers through localhost:

| Domain | Nginx Port | Upstream | Purpose |
|---|---:|---|---|
| vaka.fpna.ir | 3000 | 127.0.0.1:3002 | Frontend |
| api.vaka.fpna.ir | 8000 | 127.0.0.1:8002 | Backend API |

The frontend and backend containers publish their ports on localhost only.

## Files

- `vaka-live.conf`: Production virtual host and reverse proxy configuration.
- `vaka-debug.conf`: Defines the `vaka_debug` access log format.

## Installation

Run these commands from the repository root on the production server:

    sudo cp nginx/vaka-live.conf /etc/nginx/sites-enabled/vaka-live
    sudo cp nginx/vaka-debug.conf /etc/nginx/conf.d/vaka-debug.conf

## Validate Configuration

Before reloading Nginx, validate the configuration:

    sudo nginx -t

If the test succeeds, reload Nginx:

    sudo systemctl reload nginx

Do not reload Nginx if the configuration test fails.

## Important Notes

- These files represent the current production host configuration.
- Nginx is managed by the host operating system, not Docker Compose.
- The upstream ports must match the Docker Compose port mappings.
- The `vaka_debug` log format must be defined before it is referenced by the virtual hosts.
- Review configuration changes before applying them to production.
- This configuration does not manage TLS termination. Public HTTPS is currently handled upstream of the origin server.
