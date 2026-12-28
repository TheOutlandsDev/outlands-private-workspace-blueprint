# Private File Share Admission replay

An offline replay of an admission rule for a private file share. An enrolled device needs fresh identity evidence and an independent, fresh observation of a local path. Both records must refer to the same request and device. The examples use synthetic records and require only Python 3.10 or newer.

From the Blueprint root, run these commands.

```bash
python3 -I -B examples/private-file-share-admission-replay/replay.py
python3 -I -B -m unittest discover -s examples/private-file-share-admission-replay -p 'test_*.py'
```

| Fixture | Decision |
| --- | --- |
| Enrolled device with a fresh local observation | `ALLOW` |
| Enrolled device with a fresh remote observation | `DENY` |
| Unenrolled device with a fresh local observation | `DENY` |
| Missing identity or missing network evidence | `HOLD` |
| Stale or future-dated network evidence | `HOLD` |
| Invalid network issuer or location | `HOLD` |
| Network evidence bound to another device or request | `HOLD` |

Both `DENY` and `HOLD` keep access closed. The replay checks identity and enrollment first, then checks network evidence for enrolled devices. Each record has a separate fictional issuer. The age of a record must be between zero and its limit inclusive, measured at the request's fictional timestamp. The identity and network limits are 30 and 10 fixture time units respectively.

The fixture supplies declarations from imaginary verifiers. A real integration would need to authenticate each verifier and establish the provenance of its records. A `PASS` means every fixture matched its expected decision and reason. The program reads its bundled fixture, prints a JSON trace, and reports `live_access_changed: false`.
