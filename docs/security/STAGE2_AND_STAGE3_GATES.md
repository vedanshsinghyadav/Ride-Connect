# RideConnect — Stage 2 & Stage 3 Security Gates

## Stage 2: Continuous Module-Level Security Gate (Phases 2–8)
Every module is complete **only** when:
1. Functional tests pass (`pytest`).
2. Authorisation & IDOR/BOLA tests pass.
3. Relevant security tests pass (rate limit, concurrency, GPS privacy, webhook idempotency, WS ACLs).
4. Critical and High findings are fixed and retested with evidence.
5. Security docs and vulnerability register are updated.

## Stage 3: Pre-Deployment Penetration Testing Gate (Phase 9)
Authorized controlled testing against RideConnect local/staging infrastructure only (never external cab/payment/university systems):
- **Scope A–J**: Auth, Authz, API (Injection/XSS/Mass Assignment), Business Logic (Seat/Join/Contribution/Webhook), Android (OWASP MASVS/MASTG), GPS Privacy, File Storage, WebSockets, Cloud/CI, AI Security.
- **Deployment Verdict**: Must explicitly choose `APPROVED FOR DEPLOYMENT`, `APPROVED WITH DOCUMENTED RISKS`, or `NOT APPROVED FOR DEPLOYMENT`, distinguishing executed vs. unexecuted tests, fixed findings, open findings, and residual risks.
- **Current Pre-MVP Verdict**: `NOT APPROVED FOR DEPLOYMENT` (Phases 4–9 unbuilt; `VULN-01`..`VULN-05` open in Phase 2–3 code).
