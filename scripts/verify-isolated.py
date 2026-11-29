"""Verify SQL installation and integration in an owned, disposable Developer container.

Run with the project's Python environment from any directory. Docker must be
running and the SQL Server 2022 image must already be installed. This script
never reads .env credentials, modifies an existing container, or uses its volume.
Secrets stay in process environment. Reports go to ignored .verification/.
"""
from __future__ import annotations

import datetime as dt
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import uuid

from cryptography.fernet import Fernet
from sqlalchemy.engine import URL
import requests


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "mcr.microsoft.com/mssql/server:2022-latest"
SQLCMD = "/opt/mssql-tools18/bin/sqlcmd"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=('integration', 'operations'), default='integration')
    phase = parser.parse_args().phase
    suffix = uuid.uuid4().hex[:10]
    container = "ar-imms-verify-" + suffix
    report = ROOT / ".verification" / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + suffix)
    report.mkdir(parents=True)
    env = os.environ.copy()
    password = "Ar!9" + secrets.token_hex(24)
    dev_password = "Demo!9" + secrets.token_hex(16)
    jwt_secret = secrets.token_urlsafe(48)
    mfa_key = Fernet.generate_key().decode("ascii")
    env.update(
        MSSQL_SA_PASSWORD=password, SQLCMDPASSWORD=password,
        AR_IMMS_DEV_PASSWORD=dev_password, JWT_SECRET_KEY=jwt_secret,
        MFA_ENCRYPTION_KEY=mfa_key, AR_IMMS_ENV="development", FLASK_ENV="development",
        PYTHONIOENCODING="utf-8",
    )
    protected = (password, dev_password, jwt_secret, mfa_key)
    results = []
    owned = False
    exit_code = 0

    def redact(value: str) -> str:
        for secret in protected:
            value = value.replace(secret, "[REDACTED]")
        return value

    def run(label: str, args: list[str], *, timeout=180, check=True):
        start = time.monotonic()
        completed = subprocess.run(args, cwd=ROOT, env=env, capture_output=True,
                                   encoding="utf-8", errors="replace", timeout=timeout)
        output = redact(completed.stdout + completed.stderr)
        (report / (label + ".log")).write_text(output, encoding="utf-8")
        results.append({"check": label, "exit_code": completed.returncode,
                        "seconds": round(time.monotonic() - start, 2)})
        print(f"{label}: {'PASS' if completed.returncode == 0 else 'FAIL'}", flush=True)
        if completed.returncode and check:
            print(output[-5000:], flush=True)
            raise RuntimeError(f"{label} failed; see {report / (label + '.log')}")
        return completed

    def sql_args(*args: str):
        return ["docker", "exec", "--env", "SQLCMDPASSWORD", container, SQLCMD,
                "-S", "localhost", "-U", "sa", "-C", "-b", "-r", "1", "-l", "5", "-t", "120", *args]

    try:
        run("image", ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"])
        run("start", ["docker", "run", "--pull=never", "--detach", "--name", container,
                      "--memory", "4g", "--publish", "127.0.0.1::1433",
                      "--env", "ACCEPT_EULA=Y", "--env", "MSSQL_PID=Developer",
                      "--env", "MSSQL_SA_PASSWORD", "--env", "MSSQL_AGENT_ENABLED=true",
                      "--env", "MSSQL_MEMORY_LIMIT_MB=2048", IMAGE])
        owned = True
        deadline = time.monotonic() + 120
        while True:
            ready = subprocess.run(sql_args("-Q", "SET NOCOUNT ON; SELECT 1;"), env=env,
                                   capture_output=True, timeout=15)
            if ready.returncode == 0:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("Disposable SQL Server was not ready within 120 seconds")
            time.sleep(2)
        print("SQL Server ready", flush=True)
        port = run("port", ["docker", "port", container, "1433/tcp"]).stdout.strip().rsplit(":", 1)[1]
        env["DATABASE_URL"] = URL.create(
            "mssql+pyodbc", username="sa", password=password, host="127.0.0.1",
            port=int(port), database="AR_IMMS", query={"driver": "ODBC Driver 18 for SQL Server",
                                                       "TrustServerCertificate": "yes"},
        ).render_as_string(hide_password=False)
        run("copy-sql", ["docker", "cp", str(ROOT / "database"), container + ":/tmp/ar-imms-sql"])
        run("backup-directory", ["docker", "exec", container, "mkdir", "-p", "/var/opt/mssql/backups"])
        migrations = sorted((ROOT / "database" / "canonical").glob("*.sql"))
        if len(migrations) != 19:
            raise RuntimeError(f"Expected 19 canonical migrations, found {len(migrations)}")
        for path in migrations:
            run("migration-" + path.stem, sql_args("-i", "/tmp/ar-imms-sql/canonical/" + path.name))
        if phase == 'integration':
            # Verify that the entire deployment sequence supports a second execution.
            for path in migrations:
                run("rerun-" + path.stem, sql_args("-i", "/tmp/ar-imms-sql/canonical/" + path.name))
            for path in sorted((ROOT / "database" / "verification" / "tests").glob("*.sql")):
                run("sql-test-" + path.stem, sql_args("-i", "/tmp/ar-imms-sql/verification/tests/" + path.name))
            run("backend", [sys.executable, "-m", "unittest", "discover", "-s", "backend/tests", "-t", ".", "-p", "test_*.py", "-v"], timeout=300)
            run("collector", [sys.executable, "-m", "unittest", "discover", "-s", "collector/tests", "-v"])
        else:
            verify_http_stack(run, env, report)
            verify_operations(run, sql_args, container, report)
    except Exception as exc:
        print(redact(str(exc)), flush=True)
        exit_code = 1
    finally:
        if owned:
            # Only this process's successfully created unique container is eligible.
            try:
                cleanup = run("cleanup", ["docker", "rm", "--force", "--volumes", container], check=False)
                if cleanup.returncode:
                    exit_code = 1
                    print(f"Cleanup requires attention: container {container}", flush=True)
            except Exception as exc:
                exit_code = 1
                print(f"Cleanup requires attention: container {container}: " + redact(str(exc)), flush=True)
        (report / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        print("Verification report: " + str(report), flush=True)
    return exit_code


def verify_http_stack(run, env, report):
    """Exercise production BFF -> Flask -> SQL and the real collector over HTTP."""
    def free_port():
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            return listener.getsockname()[1]

    backend_port, web_port = free_port(), free_port()
    env.update(VERIFY_BACKEND_PORT=str(backend_port), VERIFY_WEB_URL=f'http://127.0.0.1:{web_port}',
               BACKEND_URL=f'http://127.0.0.1:{backend_port}', AR_IMMS_VERIFICATION='1')
    commands = (
        ('flask', [sys.executable, '-c', "import os; from backend.app import create_app; create_app().run(host='127.0.0.1', port=int(os.environ['VERIFY_BACKEND_PORT']), debug=False, use_reloader=False)"], ROOT, f'http://127.0.0.1:{backend_port}/health'),
        ('next', ['node', str(ROOT/'web/node_modules/next/dist/bin/next'), 'start', '-p', str(web_port), '-H', '127.0.0.1'], ROOT/'web', f'http://127.0.0.1:{web_port}/api/health'),
    )
    servers = []
    try:
        for name, args, cwd, health_url in commands:
            log = (report / (name+'-server.log')).open('w', encoding='utf-8')
            process = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            servers.append((process, log))
            deadline = time.monotonic()+45
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f'{name} exited during startup; see its server log')
                try:
                    response = requests.get(health_url, timeout=2)
                    if response.status_code == 200:
                        break
                except requests.RequestException:
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError(f'{name} health did not become ready')
                time.sleep(.5)
        run('http-workflow', [sys.executable, str(ROOT/'scripts/http-smoke.py')])
    finally:
        for process, log in reversed(servers):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
            log.close()


def verify_operations(run, sql_args, container, report):
    """Backup/restore proof and benchmarks run exclusively in the owned container."""
    backup = """
USE AR_IMMS;
CREATE TABLE dbo.verification_restore_probe (id INT NOT NULL PRIMARY KEY, phase VARCHAR(12) NOT NULL);
INSERT dbo.verification_restore_probe VALUES (1, 'full');
BACKUP DATABASE AR_IMMS TO DISK=N'/var/opt/mssql/backups/verify-full.bak' WITH INIT,CHECKSUM,COMPRESSION;
INSERT dbo.verification_restore_probe VALUES (2, 'diff');
BACKUP DATABASE AR_IMMS TO DISK=N'/var/opt/mssql/backups/verify-diff.bak' WITH DIFFERENTIAL,INIT,CHECKSUM,COMPRESSION;
INSERT dbo.verification_restore_probe VALUES (3, 'log');
BACKUP LOG AR_IMMS TO DISK=N'/var/opt/mssql/backups/verify-log.trn' WITH INIT,CHECKSUM,COMPRESSION;
"""
    run('backup-full-diff-log', sql_args('-Q', backup))
    restore = (ROOT/'database/verification/operations/15_restore_disaster_recovery.sql').read_text(encoding='utf-8')
    for old, new in [('AR_IMMS_Full_YYYYMMDD_HHMMSS.bak','verify-full.bak'), ('AR_IMMS_Diff_YYYYMMDD_HHMMSS.bak','verify-diff.bak'), ('AR_IMMS_Log_YYYYMMDD_HHMMSS.trn','verify-log.trn')]:
        restore = restore.replace(old, new)
    restore += """
IF (SELECT state_desc FROM sys.databases WHERE name=N'AR_IMMS_RestoreTest') <> N'ONLINE'
    THROW 51120, 'Restore database is not ONLINE', 1;
IF (SELECT COUNT(*) FROM AR_IMMS_RestoreTest.dbo.verification_restore_probe) <> 3
    THROW 51121, 'Restore lost full/diff/log stage rows', 1;
IF (SELECT COUNT(*) FROM AR_IMMS.sys.tables) <> (SELECT COUNT(*) FROM AR_IMMS_RestoreTest.sys.tables)
    THROW 51122, 'Restore table counts differ', 1;
PRINT 'PASS: Full -> Differential -> Log restore preserved all three phase markers.';
GO
"""
    path = report/'restore-proof.sql'
    path.write_text(restore, encoding='utf-8')
    run('copy-restore', ['docker','cp',str(path),container+':/tmp/restore-proof.sql'])
    run('restore-proof', sql_args('-i','/tmp/restore-proof.sql'))
    for name in ('21_performance_benchmark.sql', '24_scale_benchmark_1m.sql'):
        # Retain actual execution plans together with STATISTICS IO/TIME output.
        text = 'SET STATISTICS XML ON;\nGO\n' + (ROOT/'database/verification/benchmarks'/name).read_text(encoding='utf-8')
        path = report/name
        path.write_text(text, encoding='utf-8')
        run('copy-benchmark-'+name[:2], ['docker','cp',str(path),container+':/tmp/'+name])
        run('benchmark-'+name[:2], sql_args('-t','600','-y','0','-i','/tmp/'+name), timeout=660)


if __name__ == "__main__":
    raise SystemExit(main())
