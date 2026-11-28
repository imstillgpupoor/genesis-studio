# Security

Genesis Studio runs a local web server that can build and simulate scenes, load files from disk, and execute extension code. By default it listens on `127.0.0.1` only.

**Don't expose it to untrusted networks.** `--host 0.0.0.0` makes the editor reachable by anyone who can reach the port, with no authentication. For remote use, prefer an SSH tunnel (`ssh -L 8765:localhost:8765 host`).

Extensions are ordinary Python packages and run with your privileges. Install them only from sources you trust.

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's "Report a vulnerability" (Security Advisories) on the repository. Don't use public issues. We aim to acknowledge reports within a week.
