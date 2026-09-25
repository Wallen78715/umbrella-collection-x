# Preparing files for Track 1

Track 1 verifies every upload by its bytes. For each package, upload the file **and** a checksum of it.

**Easiest (any computer with Python 3.8+):**

```
python3 prepare_upload.py LION-BRAND-STUDIOS-MASTER-ARCHIVE-2026-09-25.zip
```

It writes everything to upload into `ready-to-upload/`: the file (or numbered parts, if it is large), a
`.parts.json` list when split, and a `.sha256` checksum. If an upload is refused for size, run it again with a
smaller `--part-mb` (for example `--part-mb 100`).

**Without Python** (checksum only, no splitting), any of these is accepted:

| System | Command |
|---|---|
| macOS / Linux | `shasum -a 256 FILE > FILE.sha256` |
| Windows (Command Prompt) | `certutil -hashfile FILE SHA256 > FILE.sha256` |
| Windows (PowerShell) | `Get-FileHash FILE -Algorithm SHA256 > FILE.sha256` |

File names do not matter: renamed copies, `(1)`/`(2)` downloads and split parts are all matched by content.
Also upload `umbrella-empire-track1.bundle` and its `.sha256`, so Track 1 can resume from its newest candidate.
