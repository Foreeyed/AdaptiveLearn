"""C12: operator-only host CLI. Never run through the web process."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID, uuid4


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(folder):
    files = {}
    for path in folder.rglob("*"):
        require(not path.is_symlink(), "Media symlink")
        if not path.is_dir():
            require(path.is_file(), "Unsupported file")
            files[str(path.relative_to(folder))] = checksum(path)
    return files


class Operator:
    def __init__(self, args):
        project = "adaptive-learning"
        self.compose = ["docker", "compose"]
        self.target = ""
        if args.environment == "qa":
            project = os.environ["QA_PROJECT"]
            require(re.fullmatch("adaptive-qa-[a-f0-9]{10}", project), "Bad QA project")
            self.compose += ["--env-file", "/dev/null", "-f", "docker-compose.demo.yml"]
            self.target = "adaptive_restore" if args.drill else "adaptive_demo"
        else:
            require(not args.drill, "Drill requires QA")
            self.compose += ["-f", "docker-compose.yml"]
        self.compose += ["-p", project]
        self.actor = f"'{args.admin}'" if args.admin else "NULL"
        self.root = Path(".adaptive-backups") / project
        self.media = Path(".adaptive-media") / project / (self.target or "uploads")
        self.root.mkdir(parents=True, exist_ok=True)
        self.media.mkdir(parents=True, exist_ok=True)
        self.lock = (self.root / "lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.dbname = self.sql("SELECT current_database()")
        self.revision = self.sql("SELECT version_num FROM alembic_version")
        require(re.fullmatch("[a-zA-Z0-9_]+", self.revision), "Invalid revision")
        require(self.revision == "0011_backups", "Unsupported revision")
        if args.admin:
            require(
                self.sql(
                    f"SELECT 1 FROM users WHERE id={self.actor} AND role='admin' AND status='active' AND email_verified_at IS NOT NULL"
                )
                == "1",
                "Active administrator required",
            )
        elif args.action != "automatic":
            raise ValueError("Supply --admin UUID")

    def pg(self, tool, *flags, **options):
        # No shell interpolation of client input or credentials.
        cmd = self.compose + [
            "exec",
            "-T",
            "postgres",
            "sh",
            "-ec",
            'db=${1:-$POSTGRES_DB}; shift; exec "$0" -U "$POSTGRES_USER" -d "$db" "$@"',
            tool,
            self.target,
            *flags,
        ]
        return subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL, **options)

    def sql(self, statement):
        return (
            self.pg(
                "psql",
                "-XqAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                statement,
                stdout=subprocess.PIPE,
            )
            .stdout.decode()
            .strip()
        )

    def audit(self, action, key):
        self.sql(f"""INSERT INTO audit_logs(id,created_at,user_id,action,entity_type,entity_id)
           VALUES(gen_random_uuid(),now(),(SELECT id FROM users WHERE id={self.actor}),'backup.{action}','backup',{key!r})""")

    def check(self, folder, key):
        manifest = json.loads((folder / "manifest.json").read_text())
        require(
            manifest["id"] == key and manifest["revision"] == self.revision,
            "Incompatible archive",
        )
        dump = folder / "database.dump"
        require(
            not dump.is_symlink() and checksum(dump) == manifest["sha256"],
            "Checksum mismatch",
        )
        require(
            (folder / "media").is_dir()
            and not (folder / "media").is_symlink()
            and inventory(folder / "media") == manifest["media"],
            "Media mismatch",
        )
        with dump.open("rb") as source:
            subprocess.run(
                self.compose + ["exec", "-T", "postgres", "pg_restore", "--list"],
                stdin=source,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        return manifest

    def snapshot(self, automatic=False):
        key = str(uuid4())
        folder = self.root / key
        folder.mkdir()
        kind = "automatic" if automatic else "manual"
        self.sql(f"""INSERT INTO backup_logs(id,backup_path,status,backup_type,created_by,alembic_revision,started_at)
         VALUES('{key}','{key}/database.dump','running','{kind}',{self.actor},'{self.revision}',clock_timestamp())""")
        try:
            dump = folder / "database.dump"
            with dump.open("xb") as out:
                self.pg("pg_dump", "-Fc", "--no-owner", "--no-acl", stdout=out)
            inventory(self.media)
            shutil.copytree(self.media, folder / "media", symlinks=True)
            data = {
                "id": key,
                "revision": self.revision,
                "type": kind,
                "database": self.dbname,
                "sha256": checksum(dump),
                "media": inventory(folder / "media"),
            }
            (folder / "manifest.json").write_text(json.dumps(data, sort_keys=True))
            self.check(folder, key)
            self.sql(f"""UPDATE backup_logs SET status='verified',finished_at=now(),verified_at=now(),
              file_size={dump.stat().st_size},checksum=decode('{data["sha256"]}','hex') WHERE id='{key}'""")
            self.audit("create", key)
        except (OSError, ValueError, subprocess.CalledProcessError):
            self.sql(
                f"UPDATE backup_logs SET status='failed',finished_at=now(),error_message='Backup failed' WHERE id='{key}'"
            )
            raise
        if automatic:
            backups = []
            for item in self.root.glob("*/manifest.json"):
                if not re.fullmatch("[a-f0-9-]{36}", item.parent.name):
                    continue
                old = json.loads(item.read_text())
                if (
                    old["type"] == "automatic"
                    and old["database"] == self.dbname
                    and old["id"] == item.parent.name
                ):
                    backups.append(item)
            for stale in sorted(
                backups, key=lambda f: f.stat().st_mtime_ns, reverse=True
            )[7:]:
                shutil.rmtree(stale.parent)
        return key

    def verify(self, key):
        folder = self.root / key
        try:
            manifest = self.check(folder, key)
            known = self.sql(
                f"SELECT encode(checksum,'hex') FROM backup_logs WHERE id='{key}'"
            )
            require(not known or known == manifest["sha256"], "Journal mismatch")
        except (OSError, KeyError, ValueError, subprocess.CalledProcessError):
            self.audit("verify_failed", key)
            raise
        self.sql(
            f"UPDATE backup_logs SET verified_at=now() WHERE id='{key}' AND status='verified'"
        )
        self.audit("verify", key)
        return folder

    def restore(self, key, confirmation):
        require(
            confirmation == f"{self.dbname}:{key}",
            "Confirm with --confirm DATABASE:UUID",
        )
        folder = self.verify(key)
        require(
            not subprocess.check_output(
                self.compose + ["ps", "--status", "running", "-q", "backend"]
            ).strip(),
            "Stop backend first",
        )
        subprocess.run(
            self.compose
            + ["exec", "-T", "nginx", "test", "-f", "/tmp/adaptive-maintenance"],
            check=True,
        )
        require(
            self.sql(
                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'"
            )
            == "0",
            "Database in use",
        )
        before = self.snapshot()
        print("pre-restore", before, flush=True)
        with tempfile.TemporaryDirectory(dir=self.media.parent) as tmp:
            stage = Path(tmp) / "new"
            prior = Path(tmp) / "previous"
            shutil.copytree(folder / "media", stage)
            self.media.rename(prior)
            try:
                stage.rename(self.media)
                with (folder / "database.dump").open("rb") as stream:
                    self.pg(
                        "pg_restore",
                        "--exit-on-error",
                        "--single-transaction",
                        "--clean",
                        "--if-exists",
                        "--no-owner",
                        "--no-acl",
                        stdin=stream,
                    )
            except (OSError, subprocess.CalledProcessError):
                if self.media.exists():
                    self.media.rename(stage)
                prior.rename(self.media)
                self.audit("restore_failed", key)
                raise
        # pg_dump saw its own running journal entry. Reconcile from the external archive.
        dump = folder / "database.dump"
        self.sql(f"""UPDATE refresh_sessions SET revoked_at=now() WHERE revoked_at IS NULL;
          UPDATE backup_logs SET status='verified',finished_at=now(),verified_at=now(),
          checksum=decode('{checksum(dump)}','hex'),file_size={dump.stat().st_size} WHERE id='{key}'""")
        self.audit("restore", key)
        self.audit("pre_restore", before)
        print("restored", key)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--environment", required=True, choices=["qa", "live"])
    parser.add_argument("--drill", action="store_true")
    parser.add_argument("--admin", type=UUID)
    parser.add_argument("--confirm")
    parser.add_argument("action", choices=["manual", "automatic", "verify", "restore"])
    parser.add_argument("id", nargs="?", type=UUID)
    args = parser.parse_args()
    os.umask(0o077)
    os.chdir(Path(__file__).resolve().parents[1])
    operator = Operator(args)
    if args.action in ("manual", "automatic"):
        print(operator.snapshot(args.action == "automatic"))
    elif args.id and args.action == "verify":
        operator.verify(str(args.id))
        print("verified", args.id)
    elif args.id:
        operator.restore(str(args.id), args.confirm)
    else:
        parser.error("Backup UUID required")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError):
        sys.exit(
            "Operation failed. Check privileges, maintenance mode, revision, archive, journal and available space."
        )
