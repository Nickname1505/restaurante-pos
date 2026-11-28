$ErrorActionPreference = 'Stop'
$deliveryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$deliveryFiles = @(
    'backend/app/api/auth.py',
    'backend/app/api/dependencies.py',
    'backend/app/api/employees.py',
    'backend/app/core/audit.py',
    'backend/app/core/config.py',
    'backend/app/core/employee_security.py',
    'backend/app/core/rate_limit.py',
    'backend/app/core/security.py',
    'backend/app/models/__init__.py',
    'backend/app/models/employee.py',
    'backend/app/models/audit_log.py',
    'backend/app/models/login_attempt.py',
    'backend/app/schemas/employee.py',
    'backend/app/schemas/auth.py',
    'backend/app/db/base.py',
    'backend/app/db/session.py',
    'backend/app/main.py',
    'backend/app/scripts/reset_employee_pin.py',
    'backend/alembic/versions/0003_audit_remediations.py',
    'backend/alembic/env.py',
    'backend/alembic.ini',
    'backend/pyproject.toml',
    'backend/requirements.txt',
    'backend/Dockerfile',
    'backend/.dockerignore',
    'backend/tests/conftest.py',
    'backend/tests/test_audit_remediations.py',
    'backend/tests/test_security_migration.py',
    'src/context/AuthContext.tsx',
    'src/services/api.ts',
    'src/services/authService.ts',
    'src/pages/InitialSetupPage.tsx',
    'src/components/employees/EmployeeForm.tsx',
    'tests/frontend-auth.test.mjs',
    'package.json',
    'docker-compose.yml',
    'docker-compose.test.yml',
    '.env.example',
    'deploy/Caddyfile.example',
    'scripts/test-security.ps1',
    'scripts/export-security-delivery.ps1',
    'README.md',
    'backend/README.md',
    'docs/SECURITY_DEPLOYMENT.md',
    'docs/AUDIT_REMEDIATIONS.md'
)
$deliveryText = New-Object System.Text.StringBuilder
[void]$deliveryText.AppendLine('# Código completo de las remediaciones H01–H14')
[void]$deliveryText.AppendLine()
[void]$deliveryText.AppendLine('Auditoría: 18/10/2026. Contenido completo, archivo por archivo. No contiene el archivo .env privado ni credenciales de instalación.')
[void]$deliveryText.AppendLine()
[void]$deliveryText.AppendLine('Cobertura y verificación: [matriz H01–H14](AUDIT_REMEDIATIONS.md).')
foreach ($deliveryFile in $deliveryFiles) {
    $deliveryPath = Join-Path $deliveryRoot $deliveryFile
    $deliveryExtension = [System.IO.Path]::GetExtension($deliveryFile)
    $deliveryLanguage = switch ($deliveryExtension) {
        '.py' { 'python' }
        '.tsx' { 'tsx' }
        '.ts' { 'typescript' }
        '.mjs' { 'javascript' }
        '.json' { 'json' }
        '.yml' { 'yaml' }
        '.toml' { 'toml' }
        '.ps1' { 'powershell' }
        '.md' { 'markdown' }
        default { 'text' }
    }
    [void]$deliveryText.AppendLine()
    [void]$deliveryText.AppendLine('## ' + $deliveryPath.Replace('\', '/'))
    [void]$deliveryText.AppendLine()
    [void]$deliveryText.AppendLine('````' + $deliveryLanguage)
    [void]$deliveryText.AppendLine([System.IO.File]::ReadAllText($deliveryPath).TrimEnd())
    [void]$deliveryText.AppendLine('````')
}
$deliveryOutput = Join-Path $deliveryRoot 'docs/REMEDIATION_CODE.md'
[System.IO.File]::WriteAllText($deliveryOutput, $deliveryText.ToString(), (New-Object System.Text.UTF8Encoding($false)))
Write-Output ('Entrega generada: ' + $deliveryOutput + ' (' + $deliveryFiles.Count + ' archivos)')
