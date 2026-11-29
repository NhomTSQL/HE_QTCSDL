"""Exercise PowerShell setup dispatch with fake providers, never with a database."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
POWERSHELL = shutil.which('powershell.exe') or shutil.which('pwsh')


@unittest.skipUnless(POWERSHELL, 'PowerShell is required for the installer contract tests')
class SetupDatabaseTests(unittest.TestCase):
    def dispatch(self, *, provider='Sqlcmd', fail_at='', credential=True):
        with TemporaryDirectory() as directory:
            env = os.environ.copy()
            log = Path(directory)/'calls.jsonl'
            env.update(VERIFY_CALLS=str(log), VERIFY_FAIL_AT=fail_at,
                       VERIFY_RUNNER=str(ROOT/'scripts/setup-database.ps1'), VERIFY_PROVIDER=provider,
                       VERIFY_CREDENTIAL=str(credential).lower())
            command = r'''
$ErrorActionPreference = 'Stop'
function global:sqlcmd {
    $arguments = @($args)
    $db = $arguments[[Array]::IndexOf($arguments, '-d')+1]
    $file = $arguments[[Array]::IndexOf($arguments, '-i')+1]
    @{database=$db;file=[IO.Path]::GetFileName($file);password_arg=($arguments -contains '-P');password_env=($env:SQLCMDPASSWORD -eq 'fixture-only-not-a-real-password')} | ConvertTo-Json -Compress | Add-Content -LiteralPath $env:VERIFY_CALLS -Encoding UTF8
    $global:LASTEXITCODE = 0
    if ($env:VERIFY_FAIL_AT -and $file.EndsWith($env:VERIFY_FAIL_AT)) { $global:LASTEXITCODE = 1 }
}
function global:Invoke-Sqlcmd {
    param($ConnectionString, $InputFile, [switch]$AbortOnError, $ErrorAction)
    $builder = [System.Data.SqlClient.SqlConnectionStringBuilder]::new($ConnectionString)
    @{database=$builder.InitialCatalog;file=[IO.Path]::GetFileName($InputFile);abort=[bool]$AbortOnError} | ConvertTo-Json -Compress | Add-Content -LiteralPath $env:VERIFY_CALLS -Encoding UTF8
    if ($env:VERIFY_FAIL_AT -and $InputFile.EndsWith($env:VERIFY_FAIL_AT)) { throw 'fixture provider failure' }
}
# Stop the old, incorrect provider path before it can open a real SQL connection.
function global:New-Object {
    param($TypeName, $ArgumentList)
    throw 'Raw SqlConnection must not execute SQLCMD script files'
}
$credentialArgument = @{}
if ($env:VERIFY_CREDENTIAL -eq 'true') {
    $secure = [System.Security.SecureString]::new()
    foreach ($character in 'fixture-only-not-a-real-password'.ToCharArray()) { $secure.AppendChar($character) }
    $credentialArgument.Credential = [pscredential]::new('fixture-user', $secure)
}
& $env:VERIFY_RUNNER -Provider $env:VERIFY_PROVIDER -Server '127.0.0.1,1' @credentialArgument
exit $LASTEXITCODE
'''
            result = subprocess.run([POWERSHELL,'-NoProfile','-ExecutionPolicy','Bypass','-Command',command],
                                    env=env,cwd=ROOT,capture_output=True,timeout=30)
            calls = [json.loads(line) for line in log.read_text(encoding='utf-8-sig').splitlines()] if log.exists() else []
            return result, calls

    def test_bootstrap_connects_to_master_before_target_database_exists(self):
        result, calls = self.dispatch()
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
        self.assertEqual(len(calls),19)
        self.assertEqual(calls[0]['file'],'01_create_database.sql')
        self.assertEqual(calls[0]['database'],'master')
        self.assertTrue(all(call['database']=='AR_IMMS' for call in calls[1:]))
        self.assertTrue(all(call['password_env'] for call in calls))
        self.assertTrue(all(not call['password_arg'] for call in calls))

    def test_first_provider_failure_stops_later_migrations(self):
        result, calls = self.dispatch(fail_at='02_create_tables.sql')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual([call['file'] for call in calls],['01_create_database.sql','02_create_tables.sql'])

    def test_invoke_sqlcmd_receives_files_and_aborts_on_error(self):
        result, calls = self.dispatch(provider='Invoke-Sqlcmd')
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
        self.assertEqual(len(calls),19)
        self.assertEqual(calls[0]['database'],'master')
        self.assertTrue(all(call['abort'] for call in calls))

    def test_invoke_sqlcmd_failure_stops_later_migrations(self):
        result, calls = self.dispatch(provider='Invoke-Sqlcmd', fail_at='02_create_tables.sql')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual([call['file'] for call in calls],['01_create_database.sql','02_create_tables.sql'])


if __name__ == '__main__':
    unittest.main()
