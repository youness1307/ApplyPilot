# Synology Setup

Use Container Manager with the included `docker-compose.yml`.

Host folders:

```text
/volume1/docker/job-agent/config
/volume1/docker/job-agent/private
/volume1/docker/job-agent/master-cvs
/volume1/docker/job-agent/generated
/volume1/docker/job-agent/database
/volume1/docker/job-agent/logs
/volume1/docker/job-agent/backups
```

Copy `.env.example` to `/volume1/docker/job-agent/config/.env`. Set `TZ=Asia/Dubai`.

Recommended scheduled command in Synology Task Scheduler:

```bash
cd /volume1/docker/job-agent/app && docker compose run --rm job-agent applypilot run
```

Back up `private/`, `database/`, `generated/`, and `config/`. Restore by stopping the container, replacing those folders, and starting again.

The app does not require PostgreSQL, Kubernetes, or a GPU.
