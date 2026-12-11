# GnuPG encrypted backup recovery replay

Encrypt the fictional Amber Folio archive, then recover it through a gate
that checks both GnuPG integrity status and the expected plaintext SHA-256.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, and a trusted GnuPG installation
with `gpg` and `gpgconf`. The replay was verified with GnuPG 2.2.27.

From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/gpg-backup-recovery/replay.py \
  --gpg "$(command -v gpg)" --gpgconf "$(command -v gpgconf)"
```

| Case | Expected result |
| --- | --- |
| Correct passphrase | GnuPG reports successful decryption and integrity. The recovered archive matches the seeded SHA-256 and is made available in the fixture directory. |
| Wrong passphrase | GnuPG rejects decryption. The final plaintext path is absent. |
| Damaged ciphertext | Flipping the last byte of a ciphertext copy causes an integrity failure. The final plaintext path is absent, and the original ciphertext stays intact. |

## How it works

The [seed](seed.json) fixes the contents and checksum of a two-file tar
archive. The replay generates throwaway passphrases and passes them over
standard input to GnuPG. It uses symmetric AES-256, a fresh GnuPG home, and
disables the symmetric passphrase cache.

Decryption stages output in a temporary directory because GnuPG can emit
plaintext before reporting an integrity failure. The replay links a staged
file to its final path only after decryption, integrity and SHA-256 all pass.
The test removes temporary files and stops its disposable GnuPG agent at
exit.

See [GnuPG encryption and decryption](https://www.gnupg.org/documentation/manuals/gnupg/Operational-GPG-Commands.html)
and [GnuPG passphrase and status options](https://www.gnupg.org/documentation/manuals/gnupg/GPG-Esoteric-Options.html).
