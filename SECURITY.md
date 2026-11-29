# Security Policy — RideConnect

## Project Scope & Disclaimer
RideConnect is an independent B.Tech Computer Science student project focused on **UPES students and the Dehradun region** (not officially affiliated with or endorsed by UPES). It facilitates discovery and cost-sharing for already-booked external cabs (`EXISTING_CAB`) and personal vehicle carpooling (`PERSONAL_VEHICLE`).

## Supported Versions
| Branch / Version | Security Updates |
|---|---|
| `main` (active development) | Supported |

## Reporting a Vulnerability
Please **do not** open a public GitHub Issue for security vulnerabilities, exposed credentials, or privacy bugs.

1. Report privately via **GitHub Security Advisories** (`Security` → `Advisories` → `Report a vulnerability` on this repository).
2. Include:
   - Affected endpoint, file, or workflow
   - Minimal reproduction steps (without exploiting real student data or external services)
   - Potential impact and suggested remediation
3. We aim to acknowledge reports within **48 hours** and provide a remediation plan or patch promptly.

## Non-Negotiable Security Rules for Contributors
- Never commit `.env` files, API keys, JWT/Fernet secrets, private keys, or real student/vehicle documents.
- All demo/seed data must be clearly labeled **synthetic**.
- Never bypass ride-owner approval, `female_only` safety gates, or SOS independence from AI services.

## If a Secret Is Accidentally Committed
1. **Revoke/rotate** the exposed credential immediately.
2. Identify all affected commits and branches.
3. Clean Git history only with explicit maintainer approval.
4. Configure the new credential via environment variables / secret manager and verify the old credential no longer works.
