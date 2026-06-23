# BOOT SRD

- [BOOT SRD](#boot-srd)
  - [1. Chain of Trust](#1-chain-of-trust)
  - [2. Signature Verification Failure Handling](#2-signature-verification-failure-handling)
  - [3. Boot Time Budget](#3-boot-time-budget)
  - [4. Memory Protection Before Application Handoff](#4-memory-protection-before-application-handoff)

## 1. Chain of Trust

```yaml
id: BOOT-SRD-001
Requirement: true
```

On every powerup, the system shall establish a chain of trust by cryptographically
verifying each software partition before transferring execution to it. No partition
shall execute unless all preceding verifications have passed.

<!-- mdr:links
downlinks:
  - BOOT-SDD-001
  - BOOT-SDD-002
-->
<details>
<summary>Links (2)</summary>

**Down:**
- [BOOT-SDD-001](boot_SDD.md)
- [BOOT-SDD-002](boot_SDD.md)

</details>
<!-- /mdr:links -->

## 2. Signature Verification Failure Handling

```yaml
id: BOOT-SRD-002
Requirement: true
```

If any signature verification fails during the boot sequence, the system shall
immediately halt execution, set a non-volatile fault flag, and enter a defined
safe state. The system shall not attempt to boot from an unverified image.

<!-- mdr:links
downlinks:
  - BOOT-SDD-003
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [BOOT-SDD-003](boot_SDD.md)

</details>
<!-- /mdr:links -->

## 3. Boot Time Budget

```yaml
id: BOOT-SRD-003
Requirement: true
```

The complete boot sequence, from power-on to application ready, shall complete
within 2000 milliseconds under all environmental conditions specified in the
hardware interface document.

<!-- mdr:links
downlinks:
  - BOOT-SDD-004
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [BOOT-SDD-004](boot_SDD.md)

</details>
<!-- /mdr:links -->

## 4. Memory Protection Before Application Handoff

```yaml
id: BOOT-SRD-004
Requirement: true
```

The bootloader shall configure memory protection before transferring control
to the application. Bootloader code and key material regions shall be marked
non-writable and non-readable by the application after initialization.

<!-- mdr:links
downlinks:
  - BOOT-SDD-005
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [BOOT-SDD-005](boot_SDD.md)

</details>
<!-- /mdr:links -->
