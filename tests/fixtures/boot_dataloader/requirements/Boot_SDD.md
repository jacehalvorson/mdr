# Boot SDD

- [Boot SDD](#boot-sdd)
  - [1. OTP Key Loading and Stage 1 Verification](#1-otp-key-loading-and-stage-1-verification)
  - [2. SHA-256 Digest and ECDSA Signature Verification](#2-sha-256-digest-and-ecdsa-signature-verification)
  - [3. Fault Handling on Verification Failure](#3-fault-handling-on-verification-failure)
  - [4. Boot Stage Timing Deadlines](#4-boot-stage-timing-deadlines)
  - [5. MPU Configuration Before Application Handoff](#5-mpu-configuration-before-application-handoff)

## 1. OTP Key Loading and Stage 1 Verification

```yaml
id: BOOT-SDD-001
Requirement: true
```

The primary bootloader shall retrieve the ECDSA-P256 public key from OTP memory
and use it to verify the Stage 1 image signature before transferring control.
The public key shall not be sourced from any writable memory region.

<!-- mdr:links
uplinks:
  - BOOT-SRD-001
downlinks:
  - src/boot/chain_of_trust.py#L23
  - src/boot/chain_of_trust.py#L28
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [BOOT-SRD-001](boot_SRD.md)

**Down:**
- [chain_of_trust.py:23](../../src/boot/chain_of_trust.py#L23)
- [chain_of_trust.py:28](../../src/boot/chain_of_trust.py#L28)

</details>
<!-- /mdr:links -->

## 2. SHA-256 Digest and ECDSA Signature Verification

```yaml
id: BOOT-SDD-002
Requirement: true
```

Signature verification shall compute a SHA-256 digest over the complete image
content (excluding the trailing signature field) and verify the ECDSA-P256
signature using the key loaded per BOOT-SDD-001. Verification shall use a
constant-time comparison to prevent timing side-channels.

<!-- mdr:links
uplinks:
  - BOOT-SRD-001
downlinks:
  - src/boot/image_verify.py#L10
  - src/boot/image_verify.py#L14
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [BOOT-SRD-001](boot_SRD.md)

**Down:**
- [image_verify.py:10](../../src/boot/image_verify.py#L10)
- [image_verify.py:14](../../src/boot/image_verify.py#L14)

</details>
<!-- /mdr:links -->

## 3. Fault Handling on Verification Failure

```yaml
id: BOOT-SDD-003
Requirement: true
```

On any verification failure, the bootloader shall write a fault code to NVM at
the reserved fault-log partition, assert the SAFE_STATE_OUT GPIO, and spin in a
watchdog-serviced infinite loop at reduced clock speed. No further boot stages
shall be initiated.

<!-- mdr:links
uplinks:
  - BOOT-SRD-002
downlinks:
  - src/boot/chain_of_trust.py#L34
  - src/boot/chain_of_trust.py#L40
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [BOOT-SRD-002](boot_SRD.md)

**Down:**
- [chain_of_trust.py:34](../../src/boot/chain_of_trust.py#L34)
- [chain_of_trust.py:40](../../src/boot/chain_of_trust.py#L40)

</details>
<!-- /mdr:links -->

## 4. Boot Stage Timing Deadlines

```yaml
id: BOOT-SDD-004
Requirement: true
```

The bootloader shall complete each stage within the following budgets. A hardware
watchdog with a 2500 ms window shall be active throughout; the watchdog shall not
be serviced before all verifications complete.

| Stage | Budget |
| --- | --- |
| ROM → Stage 1 verify | 200 ms |
| Stage 1 → Stage 2 verify | 300 ms |
| Stage 2 → Application ready | 1500 ms |

<!-- mdr:links
uplinks:
  - BOOT-SRD-003
downlinks:
  - src/boot/chain_of_trust.py#L47
-->
<details>
<summary>Links (2)</summary>

**Up:**
- [BOOT-SRD-003](boot_SRD.md)

**Down:**
- [chain_of_trust.py:47](../../src/boot/chain_of_trust.py#L47)

</details>
<!-- /mdr:links -->

## 5. MPU Configuration Before Application Handoff

```yaml
id: BOOT-SDD-005
Requirement: true
```

Before jumping to the application, the bootloader shall configure the MPU with
the following region attributes:

| Region | Address Range | Attributes |
| --- | --- | --- |
| Bootloader flash | 0x0000_0000 – 0x0001_FFFF | Read / Execute, no write |
| OTP shadow | 0x1FFF_0000 – 0x1FFF_03FF | Read only, no execute |
| Application SRAM | 0x2000_0000 – 0x2003_FFFF | Read / Write, no execute |

<!-- mdr:links
uplinks:
  - BOOT-SRD-004
downlinks:
  - src/boot/image_verify.py#L21
-->
<details>
<summary>Links (2)</summary>

**Up:**
- [BOOT-SRD-004](boot_SRD.md)

**Down:**
- [image_verify.py:21](../../src/boot/image_verify.py#L21)

</details>
<!-- /mdr:links -->
