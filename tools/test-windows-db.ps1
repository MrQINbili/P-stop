# Only for a disposable GitHub-hosted runner. Never use a caller-provided server.
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or
    !$env:GITHUB_ENV -or !$env:GITHUB_PATH) {
    throw 'This test requires a GitHub-hosted Windows runner.'
}

# Prefer the ODBC sqlcmd installed by Visual Studio. Go sqlcmd may also be on PATH.
$sqlRoot = Join-Path $env:ProgramFiles 'Microsoft SQL Server'
$localDB = Get-Item "$sqlRoot\*\Tools\Binn\SqlLocalDB.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$sqlcmd = Get-Item "$sqlRoot\Client SDK\ODBC\*\Tools\Binn\SQLCMD.EXE" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (!$localDB) { $localDB = (Get-Command SqlLocalDB.exe -CommandType Application).Source }
if (!$sqlcmd) { $sqlcmd = (Get-Command sqlcmd.exe -CommandType Application).Source }

$versions = & $localDB versions
if ($LASTEXITCODE -ne 0) { throw 'LocalDB version detection failed.' }
Write-Host "Available engines: $versions"
if ($versions -match '\b17\.0\b') {
    $major = 17
} elseif ($versions -match '\b16\.0\b') {
    $major = 16
    Write-Warning 'SQL Server 2022 compatibility check only. SQL Server 2025 is not installed.'
} else {
    throw 'No preinstalled SQL Server 2025 or 2022 LocalDB engine found.'
}

$instance = 'PStop' + [guid]::NewGuid().ToString('N')
& $localDB create $instance "$major.0" -s
if ($LASTEXITCODE -ne 0) { throw "Could not start LocalDB $major.0." }
$server = "(localdb)\$instance"
$info = & $localDB info $instance
if ($LASTEXITCODE -ne 0 -or ($info -join "`n") -notmatch '(?i)np:\\\\\.\\pipe\\LOCALDB#[^\s]+') {
    throw 'The new instance did not report a LocalDB pipe.'
}
$pipe = $Matches[0]

# Both targets are local to this runner. -C is scoped to this preflight probe.
$probe = @"
SET NOCOUNT ON;
IF ISNULL(CONVERT(int, SERVERPROPERTY('IsLocalDB')), 0) <> 1
   OR ISNULL(CONVERT(int, SERVERPROPERTY('ProductMajorVersion')), 0) <> $major
    THROW 51603, N'Unexpected SQL Server engine.', 1;
SELECT SERVERPROPERTY('ProductVersion') AS engine_version, SERVERPROPERTY('Edition') AS edition;
"@
& $sqlcmd -S $server -d master -C -E -b -Q $probe
if ($LASTEXITCODE -ne 0) { throw 'LocalDB Windows authentication failed.' }

$env:PSTOP_TEST_SERVER = $server
$env:PSTOP_TEST_MAJOR = "$major"
$env:PSTOP_TEST_PIPE = $pipe
@("PSTOP_TEST_SERVER=$server", "PSTOP_TEST_MAJOR=$major", "PSTOP_TEST_PIPE=$pipe") |
    Add-Content -LiteralPath $env:GITHUB_ENV -Encoding UTF8
Split-Path $sqlcmd -Parent | Add-Content -LiteralPath $env:GITHUB_PATH -Encoding UTF8
