# Data Loader SRD

- [Data Loader SRD](#data-loader-srd)
  - [1. Authenticated Software Loading](#1-authenticated-software-loading)
  - [2. ARINC 665-3 Load File Format Compliance](#2-arinc-665-3-load-file-format-compliance)
  - [3. Block-Level Load Integrity](#3-block-level-load-integrity)
  - [4. Atomic Load Operation](#4-atomic-load-operation)

## 1. Authenticated Software Loading

```yaml
id: DATALOADER-SRD-001
Requirement: true
```

The data loader shall only accept and install software load files that carry a
valid digital signature issued by the approved software authority. Unsigned or
invalidly signed load files shall be rejected before any data is written to
non-volatile memory.

<!-- mdr:links
downlinks:
  - DATALOADER-SDD-001
  - DATALOADER-SDD-002
-->
<details>
<summary>Links (2)</summary>

**Down:**
- [DATALOADER-SDD-001](dataloader_SDD.md)
- [DATALOADER-SDD-002](dataloader_SDD.md)

</details>
<!-- /mdr:links -->

## 2. ARINC 665-3 Load File Format Compliance

```yaml
id: DATALOADER-SRD-002
Requirement: true
```

The data loader shall comply with ARINC 665-3 for load file structure, part
number encoding, and transfer protocol. Target hardware identifier and part
number validation shall be performed before data transfer begins.

<!-- mdr:links
downlinks:
  - DATALOADER-SDD-001
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [DATALOADER-SDD-001](dataloader_SDD.md)

</details>
<!-- /mdr:links -->

## 3. Block-Level Load Integrity

```yaml
id: DATALOADER-SRD-003
Requirement: true
```

The data loader shall verify the integrity of each received data block before
writing it to flash. A failed integrity check shall abort the load and leave
the previously installed software partition unchanged and bootable.

<!-- mdr:links
downlinks:
  - DATALOADER-SDD-003
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [DATALOADER-SDD-003](dataloader_SDD.md)

</details>
<!-- /mdr:links -->

## 4. Atomic Load Operation

```yaml
id: DATALOADER-SRD-004
Requirement: true
```

A software load operation shall be atomic with respect to the boot chain of
trust. At no point during or after a load shall a partially written or
unverified image be reachable by the bootloader as an execution target.

<!-- mdr:links
downlinks:
  - DATALOADER-SDD-004
-->
<details>
<summary>Links (1)</summary>

**Down:**
- [DATALOADER-SDD-004](dataloader_SDD.md)

</details>
<!-- /mdr:links -->
