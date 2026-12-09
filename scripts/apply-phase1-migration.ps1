[CmdletBinding()]
param(
    [string]$DatabaseUrl,
    [string]$EnvFilePath,
    [switch]$Yes
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$migrationPath = Join-Path $repoRoot 'supabase/migrations/20261208000100_phase1_control_plane.sql'

if (-not (Test-Path -LiteralPath $migrationPath -PathType Leaf)) {
    throw "Migration file not found: $migrationPath"
}

if ([string]::IsNullOrWhiteSpace($DatabaseUrl)) {
    $DatabaseUrl = $env:DATABASE_URL
}

if ([string]::IsNullOrWhiteSpace($DatabaseUrl)) {
    if ([string]::IsNullOrWhiteSpace($EnvFilePath)) {
        $EnvFilePath = Join-Path $repoRoot '.env'
    }

    if (Test-Path -LiteralPath $EnvFilePath -PathType Leaf) {
        $databaseUrlLine = Get-Content -LiteralPath $EnvFilePath |
            Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } |
            Select-Object -Last 1

        if ($databaseUrlLine) {
            $DatabaseUrl = $databaseUrlLine -replace '^\s*DATABASE_URL\s*=\s*', ''
            $DatabaseUrl = $DatabaseUrl.Trim()
            if ($DatabaseUrl.Length -ge 2 -and
                (($DatabaseUrl.StartsWith('"') -and $DatabaseUrl.EndsWith('"')) -or
                 ($DatabaseUrl.StartsWith("'") -and $DatabaseUrl.EndsWith("'")))) {
                $DatabaseUrl = $DatabaseUrl.Substring(1, $DatabaseUrl.Length - 2)
            }
        }
    }
}

if ([string]::IsNullOrWhiteSpace($DatabaseUrl)) {
    throw 'DATABASE_URL is required. Set it in the environment, in .env, or pass -DatabaseUrl.'
}

try {
    $databaseUri = [Uri]$DatabaseUrl
} catch {
    throw 'DATABASE_URL must be a PostgreSQL URI. The value was not printed.'
}

if ($databaseUri.Scheme -notin @('postgres', 'postgresql') -or
    [string]::IsNullOrWhiteSpace($databaseUri.Host) -or
    [string]::IsNullOrWhiteSpace($databaseUri.UserInfo) -or
    [string]::IsNullOrWhiteSpace($databaseUri.AbsolutePath.Trim('/'))) {
    throw 'DATABASE_URL must include a PostgreSQL scheme, host, username, password, and database name.'
}

$userInfo = [Uri]::UnescapeDataString($databaseUri.UserInfo)
$separator = $userInfo.IndexOf(':')
if ($separator -lt 1 -or $separator -eq ($userInfo.Length - 1)) {
    throw 'DATABASE_URL must include username and password. The value was not printed.'
}

$databaseName = [Uri]::UnescapeDataString($databaseUri.AbsolutePath.Trim('/'))
$pgPort = if ($databaseUri.IsDefaultPort -or $databaseUri.Port -lt 1) { '5432' } else { [string]$databaseUri.Port }
$pgSslMode = 'require'

foreach ($queryPart in $databaseUri.Query.TrimStart('?').Split('&')) {
    if ($queryPart -match '^sslmode=(.+)$') {
        $pgSslMode = [Uri]::UnescapeDataString($Matches[1])
    }
}

$pgEnvironmentNames = @('PGHOST', 'PGPORT', 'PGUSER', 'PGPASSWORD', 'PGDATABASE', 'PGSSLMODE')
$previousPgEnvironment = @{}
foreach ($name in $pgEnvironmentNames) {
    $previousPgEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    $env:PGHOST = $databaseUri.Host
    $env:PGPORT = $pgPort
    $env:PGUSER = [Uri]::UnescapeDataString($userInfo.Substring(0, $separator))
    $env:PGPASSWORD = [Uri]::UnescapeDataString($userInfo.Substring($separator + 1))
    $env:PGDATABASE = $databaseName
    $env:PGSSLMODE = $pgSslMode

    $psqlCommand = Get-Command 'psql' -ErrorAction SilentlyContinue
    if (-not $psqlCommand) {
        throw 'psql was not found. Install PostgreSQL command-line tools and ensure psql is on PATH.'
    }

    $target = "$databaseName@$($databaseUri.Host):$pgPort"
    Write-Host "Checking migration target: $target"

    $schemaState = & $psqlCommand.Source --no-psqlrc --quiet --tuples-only --no-align `
        --set=ON_ERROR_STOP=1 `
        --command "SELECT CASE WHEN to_regnamespace('sti_control') IS NULL THEN 'absent' ELSE 'present' END"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not inspect the database (psql exit code $LASTEXITCODE)."
    }

    if (($schemaState | Out-String).Trim() -ne 'absent') {
        throw 'Schema sti_control already exists. Refusing to rerun this one-off SQL migration.'
    }

    if (-not $Yes) {
        $confirmation = Read-Host "Apply the Phase 1 control-plane migration to $target? Type APPLY to continue"
        if ($confirmation -cne 'APPLY') {
            throw 'Migration cancelled; no SQL was applied.'
        }
    }

    Write-Host "Applying migration: $([IO.Path]::GetFileName($migrationPath))"
    & $psqlCommand.Source --no-psqlrc --set=ON_ERROR_STOP=1 --file $migrationPath
    if ($LASTEXITCODE -ne 0) {
        throw "Migration failed (psql exit code $LASTEXITCODE). Review the PostgreSQL error above."
    }

    Write-Host 'Migration applied successfully.'
} finally {
    foreach ($name in $pgEnvironmentNames) {
        [Environment]::SetEnvironmentVariable($name, $previousPgEnvironment[$name], 'Process')
    }
}
