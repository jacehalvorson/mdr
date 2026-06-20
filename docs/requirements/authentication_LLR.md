# Software Requirements — Authentication

## TOTP Verification

```yaml
id: LLR-001
Requirement: true
RequirementState: Accepted
uplinks: [HLR-001]
downlinks:
  - src/auth/mfa.py#verify_totp
  - src/auth/mfa.py#generate_totp_secret
```

The system shall implement TOTP-based two-factor verification per RFC 6238,
using a 30-second time step and SHA-1 HMAC.

---

## Session Expiry Enforcement

```yaml
id: LLR-002
Requirement: true
RequirementState: Draft
uplinks: [HLR-002]
downlinks:
  - src/auth/session.py#enforce_expiry
```

The session manager shall check idle and absolute timeouts on every
authenticated request and invalidate expired sessions immediately.
