param(
    [string]$PythonCommand = "python",
    [string]$InstallerScript = "",
    [switch]$VerifyOnly
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Get-SkillFileHash([string]$Path) {
    $stream = [System.IO.File]::OpenRead($Path)
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [System.BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace("-", "")
    } finally {
        $algorithm.Dispose()
        $stream.Dispose()
    }
}

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$skillsRoot = Join-Path $projectRoot ".agents/skills"
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot "frontend-skills.json") -Raw | ConvertFrom-Json

if (-not $VerifyOnly) {
    if (-not $InstallerScript) {
        $codexDirectory = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
        $InstallerScript = Join-Path $codexDirectory "skills/.system/skill-installer/scripts/install-skill-from-github.py"
    }
    if (-not (Test-Path -LiteralPath $InstallerScript -PathType Leaf)) {
        throw "No se encontro Skill Installer. Indica su ruta con -InstallerScript."
    }
    & $PythonCommand --version
    if ($LASTEXITCODE -ne 0) { throw "Python 3.10+ no esta disponible. Usa -PythonCommand con su ruta." }
}

foreach ($skill in $manifest.skills) {
    $destination = Join-Path $skillsRoot $skill.name
    $skillFile = Join-Path $destination "SKILL.md"
    $receiptFile = Join-Path $destination ".installation.json"

    if (Test-Path -LiteralPath $destination) {
        if (-not (Test-Path -LiteralPath $skillFile -PathType Leaf) -or -not (Test-Path -LiteralPath $receiptFile -PathType Leaf)) {
            throw "Instalacion previa sin verificar: $destination. No se sobrescribira."
        }
        $receipt = Get-Content -LiteralPath $receiptFile -Raw | ConvertFrom-Json
        $actualHash = Get-SkillFileHash $skillFile
        if ($receipt.repo -ne $skill.repo -or $receipt.path -ne $skill.path -or $receipt.ref -ne $skill.ref -or $receipt.skillSha256 -ne $actualHash) {
            throw "La skill $($skill.name) difiere del manifiesto o fue modificada. No se sobrescribira."
        }
        Write-Output "Verificada: $($skill.name) @ $($skill.ref)"
        continue
    }

    if ($VerifyOnly) { throw "Falta la skill $($skill.name). Ejecuta la instalacion primero." }

    & $PythonCommand $InstallerScript --repo $skill.repo --path $skill.path --ref $skill.ref --name $skill.name --dest $skillsRoot --method download
    if ($LASTEXITCODE -ne 0) { throw "Fallo la instalacion de $($skill.name). Se detuvo el proceso." }

    [ordered]@{
        repo = $skill.repo
        path = $skill.path
        ref = $skill.ref
        skillSha256 = Get-SkillFileHash $skillFile
    } | ConvertTo-Json | Set-Content -LiteralPath $receiptFile -Encoding utf8
    Write-Output "Instalada: $($skill.name)"
}
