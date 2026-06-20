# Data Storage Requirements

---

## HLR-003: Encryption at Rest

```yaml
id: HLR-003
type: HLR
status: REVIEW
priority: HIGH
tags: [security, storage]
```

All persistent user data shall be encrypted at rest using AES-256-GCM.

---

## LLR-003: Database Encryption Key Management

```yaml
id: LLR-003
type: LLR
status: DRAFT
links: [HLR-003]
tags: [security, storage]
```

Encryption keys shall be stored in the configured secrets manager and rotated
on a 90-day schedule. No key material shall appear in application logs or
environment variables.
