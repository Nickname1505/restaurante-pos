$ErrorActionPreference = 'Stop'
$auditProject = 'pos-security-audit-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
$auditPreviousPassword = $env:TEST_POSTGRES_PASSWORD
$auditComposeFile = Join-Path $PSScriptRoot '../docker-compose.test.yml'
$auditBytes = New-Object byte[] 32
$auditRng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$auditRng.GetBytes($auditBytes)
$env:TEST_POSTGRES_PASSWORD = [System.BitConverter]::ToString($auditBytes).Replace('-', '').ToLowerInvariant()
$auditExitCode = 1
try {
    docker compose -p $auditProject -f $auditComposeFile up --build --abort-on-container-exit --exit-code-from tests
    $auditExitCode = $LASTEXITCODE
} finally {
    docker compose -p $auditProject -f $auditComposeFile down --remove-orphans
    $env:TEST_POSTGRES_PASSWORD = $auditPreviousPassword
    $auditRng.Dispose()
}
exit $auditExitCode
