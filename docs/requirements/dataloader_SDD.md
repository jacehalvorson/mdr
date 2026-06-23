# Data Loader SDD

- [Data Loader SDD](#data-loader-sdd)
  - [ARINC 665-3 Header Parsing and Part Number Validation](#arinc-665-3-header-parsing-and-part-number-validation)
  - [Per-Part ECDSA Signature Verification](#per-part-ecdsa-signature-verification)
  - [Block-Level CRC-32 Verification](#block-level-crc-32-verification)
  - [Dual-Bank Atomic Flash Write with Activation Handoff](#dual-bank-atomic-flash-write-with-activation-handoff)

## ARINC 665-3 Header Parsing and Part Number Validation

```yaml
id: DATALOADER-SDD-001
Requirement: true
```

The loader shall parse the ARINC 665-3 Load File Header and validate that the
Target Hardware Identifier and part numbers match the installed hardware
configuration before initiating any data transfer. A mismatch shall generate a
load-abort status and be logged to the maintenance data recorder.

<!-- mdr:links
uplinks:
  - DATALOADER-SRD-001
  - DATALOADER-SRD-002
downlinks:
  - src/dataloader/loader.py#L27
  - src/dataloader/loader.py#L35
-->
<details>
<summary>Links (4)</summary>

**Up:**
- [DATALOADER-SRD-001](dataloader_SRD.md)
- [DATALOADER-SRD-002](dataloader_SRD.md)

**Down:**
- [loader.py:27](../../src/dataloader/loader.py#L27)
- [loader.py:35](../../src/dataloader/loader.py#L35)

</details>
<!-- /mdr:links -->

## Per-Part ECDSA Signature Verification

```yaml
id: DATALOADER-SDD-002
Requirement: true
```

Each load file part shall have its ECDSA-P256 signature verified against the
software authority public key before any part data is written to flash. The
public key shall be read from OTP memory, using the same key slot as the
boot chain of trust per BOOT-SDD-001.

<!-- mdr:links
uplinks:
  - DATALOADER-SRD-001
downlinks:
  - src/dataloader/loader.py#L39
  - src/dataloader/integrity.py#L16
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [DATALOADER-SRD-001](dataloader_SRD.md)

**Down:**
- [loader.py:39](../../src/dataloader/loader.py#L39)
- [integrity.py:16](../../src/dataloader/integrity.py#L16)

</details>
<!-- /mdr:links -->

## Block-Level CRC-32 Verification

```yaml
id: DATALOADER-SDD-003
Requirement: true
```

The loader shall compute CRC-32/MPEG-2 over each received 512-byte block and
compare against the value in the block header before writing. A mismatch shall
trigger a NAK response and increment the retry counter. After 3 consecutive
failures on the same block, the load shall be aborted and the retry count
recorded in the fault log.

<!-- mdr:links
uplinks:
  - DATALOADER-SRD-003
downlinks:
  - src/dataloader/integrity.py#L10
  - src/dataloader/loader.py#L45
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [DATALOADER-SRD-003](dataloader_SRD.md)

**Down:**
- [integrity.py:10](../../src/dataloader/integrity.py#L10)
- [loader.py:45](../../src/dataloader/loader.py#L45)

</details>
<!-- /mdr:links -->

## Dual-Bank Atomic Flash Write with Activation Handoff

```yaml
id: DATALOADER-SDD-004
Requirement: true
```

Load data shall be written exclusively to the inactive flash bank. The
active-image pointer in NVM shall be updated only after the complete image
SHA-256 and ECDSA-P256 signature have been re-verified post-write. An
interrupted load shall leave the active-image pointer and the previously
installed image unchanged.

The activation sequence:

1. Write all parts to inactive bank.
2. Re-verify full-image SHA-256.
3. Re-verify ECDSA-P256 signature over the hash.
4. Write new active-image pointer to NVM (single atomic word write).
5. Return load-complete status to ground station.

<!-- mdr:links
uplinks:
  - DATALOADER-SRD-004
downlinks:
  - src/dataloader/loader.py#L52
  - src/dataloader/loader.py#L59
-->
<details>
<summary>Links (3)</summary>

**Up:**
- [DATALOADER-SRD-004](dataloader_SRD.md)

**Down:**
- [loader.py:52](../../src/dataloader/loader.py#L52)
- [loader.py:59](../../src/dataloader/loader.py#L59)

</details>
<!-- /mdr:links -->
