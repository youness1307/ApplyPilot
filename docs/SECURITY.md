# Security

Private data is ignored under `config/private/`, `private/`, and `master-cvs/`.

Rules:

- No API keys, passwords, resumes, contact files, or populated career facts in Git.
- Manual URL ingestion accepts only public `http` and `https` URLs and blocks local hosts.
- Logs must not include full tokens.
- Gmail integration should use least-privilege app passwords or mounted exported alerts.
- Generated CV packages are written only to mounted `/data/generated`.
- The app cannot submit applications or send recruiter/employer messages.

Protect the dashboard or CLI access with Tailscale, VPN, or Synology reverse proxy controls.
