# System Requirements — Authentication

## Multi-Factor Authentication

```yaml
id: HLR-001
Requirement: true
RequirementState: Accepted
downlinks: [LLR-001]
```

The system shall require multi-factor authentication for all user logins.
MFA significantly reduces the risk of unauthorized access from compromised passwords.

---

## Session Management

```yaml
id: HLR-002
Requirement: true
RequirementState: Accepted
downlinks: [LLR-002]
```

The system shall enforce session timeouts and provide secure session invalidation.

| Mode | Idle Timeout | Absolute Timeout |
|------|-------------|-----------------|
| MFA  | 30 min      | 8 h             |
| SSO  | 60 min      | 12 h            |
