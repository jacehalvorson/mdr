# Software Requirements — Data Storage

## Database Encryption Key Management

```yaml
id: LLR-003
Requirement: true
RequirementState: Draft
uplinks: [HLR-003]
```

Encryption keys shall be stored in the configured secrets manager and rotated
on a 90-day schedule. No key material shall appear in application logs or
environment variables.
