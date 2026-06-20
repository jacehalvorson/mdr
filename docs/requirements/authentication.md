# Authentication Requirements

This document covers all requirements related to user authentication.

---

## HLR-001: Multi-Factor Authentication

```yaml
id: HLR-001
type: HLR
status: APPROVED
priority: HIGH
tags: [security, auth]
```

The system shall require multi-factor authentication for all user logins.
MFA significantly reduces the risk of unauthorized access from compromised passwords.

---

## HLR-002: Session Management

```yaml
id: HLR-002
type: HLR
status: APPROVED
priority: HIGH
tags: [security, auth, session]
```

The system shall enforce session timeouts and provide secure session invalidation.

| Mode | Idle Timeout | Absolute Timeout |
|------|-------------|-----------------|
| MFA  | 30 min      | 8 h             |
| SSO  | 60 min      | 12 h            |

---

## LLR-001: TOTP Verification

```yaml
id: LLR-001
type: LLR
status: APPROVED
links: [HLR-001]
implements:
  - src/auth/mfa.py#verify_totp
  - src/auth/mfa.py#generate_totp_secret
tags: [security, auth]
```

The system shall implement TOTP-based two-factor verification per RFC 6238,
using a 30-second time step and SHA-1 HMAC.

---

## LLR-002: Session Expiry Enforcement

```yaml
id: LLR-002
type: LLR
status: DRAFT
links: [HLR-002]
implements:
  - src/auth/session.py#enforce_expiry
tags: [security, session]
```

The session manager shall check idle and absolute timeouts on every
authenticated request and invalidate expired sessions immediately.
