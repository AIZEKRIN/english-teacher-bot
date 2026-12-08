# Security Policy

## Supported Versions

Only the current release line receives security fixes. The shipped version is
defined by the `VERSION` file (currently 1.1.3).

| Version | Supported          |
| ------- | ------------------ |
| 1.1.x   | :white_check_mark: |
| < 1.1   | :x:                |

## Reporting a Vulnerability

Please report security issues privately - do not open a public issue.

- Contact: vasek88abdukarimov@gmail.com
- Or use GitHub "Report a vulnerability" (Security tab -> Advisories)

Please include: affected version, reproduction steps, and the impact you saw.

## Response Times

- Acknowledgement: within 3 business days
- Initial assessment: within 7 business days
- Fix / mitigation: as soon as practical; you are notified when it ships.

## Scope

In scope: the bot source in `src/`, deployment scripts (`update.sh`,
`backup.sh`, `docker-compose*.yml`), and configuration/secret handling
(`.env`, `.env.example`).

Out of scope: third-party services and their APIs (Telegram, RouterAI).

## Secret Handling

This repository is public, so never commit real credentials:

- `.env` is gitignored and must never be committed.
- `.env.example` must contain placeholders only.
- If a secret was ever committed, **revoke it at the provider** - deleting the
  line from a file does not invalidate the leaked value.
