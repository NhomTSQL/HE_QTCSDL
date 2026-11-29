<#PSScriptInfo
Version = 1.0
GUID = $(guid)
Description = "Runs AR-IMMS canonical SQL Server scripts in deployable order."
#>

[CmdletBinding(DefaultParameterSetName = 'Sqlcmd')]
param(
    [Parameter(Mandatory = $false)]
    [string]$Database = 'AR_IMMS',

    [Parameter(Mandatory = $false)]
    [string]$Server = 'localhost,1433',

    [Parameter(Mandatory = $false)]
    [System.Management.Automation.PSCredential]$Credential,

    [Parameter(Mandatory = $true)]
    [ValidateSet('Sqlcmd','Invoke-Sqlcmd')]
    [string]$Provider = 'Sqlcmd',

    [Parameter(Mandatory = $false)]
    [switch]$DryRun
)

# Canonical install order from database/MIGRATION_GUIDE_SQLSERVER.md. Reset/test/benchmark/restore scripts
# are intentionally excluded and must never run here.
$ScriptOrder = @(
    '01_create_database.sql',
    '02_create_tables.sql',
    '03_seed_data.sql',
    '04_procedures_triggers_views.sql',
    '05_retention_policy.sql',
    '08_dev_node_api_key.sql',
    '09_auth_procedures.sql',
    '10_agent_job_heartbeat.sql',
    '12_backup_recovery_model.sql',
    '13_backup_jobs.sql',
    '14_backup_cleanup.sql',
    '16_alert_dedupe.sql',
    '17_dashboard_api_procedures.sql',
    '19_security_and_core_fixes.sql',
    '20_extended_features_procedures.sql',
    '22_scale_architecture.sql',
    '23_least_privilege_login.sql',
    '25_password_recovery.sql',
    '26_security_hardening.sql'
)

$ScriptRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\database\canonical')).Path
$Errors = @()

if (!$DryRun -and $Provider -eq 'Invoke-Sqlcmd' -and !$Credential) {
    $Credential = Get-Credential -Message 'Enter SQL Server credentials'
}

if ($DryRun) {
    Write-Host 'DRY RUN - scripts that would execute:' -ForegroundColor Cyan
    foreach ($file in $ScriptOrder) {
        Write-Host ("  {0}" -f (Join-Path $ScriptRoot $file))
    }
    return
}

foreach ($file in $ScriptOrder) {
    $path = Join-Path $ScriptRoot $file

    if (!(Test-Path $path)) {
        Write-Error "Missing script: $path"
        exit 1
    }

    Write-Host ("[RUN] {0}" -f $file) -ForegroundColor Green

    # A fresh install cannot connect to AR_IMMS until script 01 creates it.
    $scriptDatabase = if ($file -eq '01_create_database.sql') { 'master' } else { $Database }

    if ($Provider -eq 'Sqlcmd') {
        $hadSqlcmdPassword = Test-Path Env:\SQLCMDPASSWORD
        $previousSqlcmdPassword = $env:SQLCMDPASSWORD
        try {
            if ($Credential) {
                $env:SQLCMDPASSWORD = $Credential.GetNetworkCredential().Password
                $result = & sqlcmd -S $Server -d $scriptDatabase -C -U $Credential.UserName -i "$path" -b
            }
            else {
                Remove-Item Env:\SQLCMDPASSWORD -ErrorAction SilentlyContinue
                $result = & sqlcmd -S $Server -d $scriptDatabase -C -E -i "$path" -b
            }
        }
        finally {
            if ($hadSqlcmdPassword) {
                $env:SQLCMDPASSWORD = $previousSqlcmdPassword
            }
            else {
                Remove-Item Env:\SQLCMDPASSWORD -ErrorAction SilentlyContinue
            }
        }

        if ($LASTEXITCODE -ne 0) {
            $Errors += $file
            Write-Error "FAILED: $file"
            break
        }
    }
    else {
        # The module understands GO batches and SQLCMD commands such as :setvar.
        # Raw SqlCommand.ExecuteNonQuery cannot execute these script files.
        try {
            $builder = [System.Data.SqlClient.SqlConnectionStringBuilder]::new()
            $builder['Data Source'] = $Server
            $builder['Initial Catalog'] = $scriptDatabase
            $builder['User ID'] = $Credential.UserName
            $builder['Password'] = $Credential.GetNetworkCredential().Password
            $builder['TrustServerCertificate'] = $true
            $builder['Encrypt'] = $true
            Invoke-Sqlcmd -ConnectionString $builder.ConnectionString -InputFile $path `
                -AbortOnError -QueryTimeout 300 -ErrorAction Stop | Out-Null
        }
        catch {
            $Errors += $file
            Write-Error "FAILED: $file`n$($_.Exception.Message)"
            break
        }
    }
}

if ($Errors.Count -gt 0) {
    Write-Host "Setup aborted after $($Errors.Count) failure(s): $($Errors -join ', ')" -ForegroundColor Red
    exit 1
}

Write-Host 'SQL Server canonical setup completed successfully.' -ForegroundColor Green

