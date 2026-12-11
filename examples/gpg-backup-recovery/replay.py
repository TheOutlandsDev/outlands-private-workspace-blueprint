"""Recover an invented encrypted archive only after both checks pass."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import subprocess
import tarfile
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def environment(workspace):
    return {"HOME": str(workspace), "PATH": os.defpath, "LC_ALL": "C"}


def make_archive(path, files):
    require(set(files) == {"ledger.txt", "status.txt"}, "Unexpected fictional archive files.")
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as archive:
        for name, text in sorted(files.items()):
            body = text.encode("utf-8")
            member = tarfile.TarInfo(name)
            member.mode = 0o644
            member.size = len(body)
            archive.addfile(member, BytesIO(body))


def gpg_command(gpg, home, passphrase, *args):
    result = subprocess.run(
        [
            gpg, "--no-options", "--homedir", home, "--batch", "--no-tty",
            "--pinentry-mode", "loopback", "--no-symkey-cache",
            "--passphrase-fd", "0", "--status-fd", "1", *args,
        ],
        cwd=home.parent, env=environment(home.parent),
        input=(passphrase + "\n").encode("ascii"), capture_output=True, timeout=20,
    )
    codes = {line.split()[1] for line in result.stdout.splitlines() if line.startswith(b"[GNUPG:] ")}
    return result.returncode, codes


def recover(gpg, home, passphrase, ciphertext, destination, expected_hash):
    with TemporaryDirectory(prefix="decrypt-", dir=destination.parent) as scratch:
        staged = Path(scratch) / "archive.tar"
        code, status = gpg_command(gpg, home, passphrase, "--output", staged, "--decrypt", ciphertext)
        if code == 0 and {b"DECRYPTION_OKAY", b"GOODMDC"} <= status:
            require(sha256(staged.read_bytes()).hexdigest() == expected_hash,
                    "Recovered archive hash differs from the seed.")
            os.link(staged, destination)
    return code, status


def replay(gpg, workspace, home, seed):
    source = workspace / "fictional-backup.tar"
    ciphertext = workspace / "sealed.gpg"
    expected = seed["archive_sha256"]
    make_archive(source, seed["files"])
    require(sha256(source.read_bytes()).hexdigest() == expected, "Source archive hash differs from the seed.")
    passphrase = "fixture-" + token_urlsafe(32)
    wrong = "wrong-" + token_urlsafe(32)
    code, status = gpg_command(
        gpg, home, passphrase, "--cipher-algo", "AES256", "--compress-algo", "none",
        "--output", ciphertext, "--symmetric", source,
    )
    require(code == 0 and b"END_ENCRYPTION" in status, "GnuPG failed to encrypt the fixture.")
    sealed = ciphertext.read_bytes()

    restored = workspace / "restored.tar"
    code, _ = recover(gpg, home, passphrase, ciphertext, restored, expected)
    require(code == 0 and restored.is_file() and sha256(restored.read_bytes()).hexdigest() == expected,
            "The recovered archive was not released with the expected hash.")
    print("PASS correct passphrase: the recovered archive matched the seeded SHA-256.")

    denied = workspace / "wrong-passphrase.tar"
    code, status = recover(gpg, home, wrong, ciphertext, denied, expected)
    require(code != 0 and b"DECRYPTION_FAILED" in status and not denied.exists(),
            "The wrong passphrase did not fail without releasing a file.")
    print("PASS wrong passphrase: GnuPG failed and no final plaintext appeared.")

    altered = workspace / "damaged.gpg"
    altered.write_bytes(sealed[:-1] + bytes([sealed[-1] ^ 1]))
    rejected = workspace / "damaged-recovery.tar"
    code, status = recover(gpg, home, passphrase, altered, rejected, expected)
    require(code != 0 and b"BADMDC" in status and not rejected.exists(),
            "The damaged ciphertext did not fail integrity checking without releasing a file.")
    require(ciphertext.read_bytes() == sealed and not list(workspace.glob("decrypt-*")),
            "The original ciphertext changed or staging files remain.")
    print("PASS damaged ciphertext: integrity failed and no final plaintext appeared.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpg", default="/usr/bin/gpg", type=Path)
    parser.add_argument("--gpgconf", default="/usr/bin/gpgconf", type=Path)
    args = parser.parse_args()
    try:
        gpg = args.gpg.resolve(strict=True)
        gpgconf = args.gpgconf.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="gpg-backup-", dir="/tmp") as scratch:
            workspace = Path(scratch)
            home = workspace / "gnupg"
            home.mkdir(mode=0o700)
            try:
                replay(gpg, workspace, home, seed)
            finally:
                stop = subprocess.run(
                    [gpgconf, "--homedir", home, "--kill", "gpg-agent"],
                    cwd=workspace, env=environment(workspace), stdin=subprocess.DEVNULL,
                    capture_output=True, timeout=5,
                )
                require(stop.returncode == 0, "Could not stop the disposable GnuPG agent.")
    except (OSError, json.JSONDecodeError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing or recovering the fictional archive.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS GnuPG encrypted backup recovery: 3/3 cases.")


if __name__ == "__main__":
    main()
