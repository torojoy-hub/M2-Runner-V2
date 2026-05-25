@echo off
setlocal
cd /d "%~dp0"
echo [RUNNER V2] Checking update...

powershell -NoProfile -ExecutionPolicy Bypass -Command "$bat='%~f0'; $out='%~dp0update_runner_v2.ps1'; $lines=Get-Content -LiteralPath $bat; $idx=[Array]::IndexOf($lines, '# POWERSHELL_SCRIPT_BEGIN'); if ($idx -lt 0) { Write-Host 'Embedded updater script not found.'; exit 1 }; $script=$lines[($idx+1)..($lines.Length-1)] -join [Environment]::NewLine; $utf8=New-Object System.Text.UTF8Encoding($false); [System.IO.File]::WriteAllText($out, $script, $utf8)"
if errorlevel 1 (
  echo [RUNNER V2] Failed to extract updater script.
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update_runner_v2.ps1"
echo.
pause
exit /b

# POWERSHELL_SCRIPT_BEGIN
param(
  [string]$ManifestUrl = "https://raw.githubusercontent.com/torojoy-hub/GameBot_M2_YOLO_Runner/main/updates/runner_v2_latest.json"
)

$ErrorActionPreference = "Stop"

function Write-Step([string]$Text) {
  Write-Host "[RUNNER V2 Updater] $Text"
}

function Normalize-RelPath([string]$Path) {
  return (($Path -replace "\\", "/").TrimStart("/"))
}

function Is-ProtectedPath([string]$RelPath, [object[]]$ProtectedFiles) {
  $norm = Normalize-RelPath $RelPath
  foreach ($item in $ProtectedFiles) {
    $p = Normalize-RelPath ([string]$item)
    if ($norm.Equals($p, [System.StringComparison]::OrdinalIgnoreCase)) {
      return $true
    }
    if ($norm.StartsWith($p.TrimEnd("/") + "/", [System.StringComparison]::OrdinalIgnoreCase)) {
      return $true
    }
  }
  return $false
}

try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

  $root = (Resolve-Path $PSScriptRoot).Path
  $localVersionPath = Join-Path $root "version_v2.txt"
  $currentVersion = ""
  if (Test-Path -LiteralPath $localVersionPath) {
    $currentVersion = (Get-Content -LiteralPath $localVersionPath -Raw).Trim()
  }

  Write-Step "Local version: $currentVersion"
  Write-Step "Manifest: $ManifestUrl"

  $workDir = Join-Path $root "temp\updater_v2"
  if (Test-Path -LiteralPath $workDir) {
    Remove-Item -LiteralPath $workDir -Recurse -Force
  }
  New-Item -ItemType Directory -Path $workDir -Force | Out-Null

  $manifestPath = Join-Path $workDir "runner_v2_latest.json"
  Invoke-WebRequest -Uri $ManifestUrl -OutFile $manifestPath -UseBasicParsing
  $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json

  if (-not $manifest.version) {
    throw "Invalid manifest: missing version."
  }
  if ($currentVersion -eq ([string]$manifest.version)) {
    Write-Step "Already latest: $currentVersion"
    exit 0
  }
  if (-not $manifest.url) {
    throw "Invalid manifest: missing patch url."
  }

  Write-Step "Remote version: $($manifest.version)"
  if ($manifest.message) {
    Write-Step "Message: $($manifest.message)"
  }

  $patchPath = Join-Path $workDir "runner_v2_patch.zip"
  Write-Step "Downloading patch..."
  Invoke-WebRequest -Uri ([string]$manifest.url) -OutFile $patchPath -UseBasicParsing

  if ($manifest.sha256 -and ([string]$manifest.sha256).Trim().Length -gt 0) {
    $actual = (Get-FileHash -LiteralPath $patchPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $expected = ([string]$manifest.sha256).Trim().ToLowerInvariant()
    if ($actual -ne $expected) {
      throw "Patch checksum mismatch. expected=$expected actual=$actual"
    }
    Write-Step "Checksum OK."
  }

  $extractDir = Join-Path $workDir "patch"
  Expand-Archive -LiteralPath $patchPath -DestinationPath $extractDir -Force

  $protectedFiles = @("logs", "temp", ".venv", "update_backups")
  if ($manifest.protectedFiles) {
    $protectedFiles += @($manifest.protectedFiles)
  }

  $files = @()
  if ($manifest.files) {
    $files = @($manifest.files)
  } else {
    $files = Get-ChildItem -LiteralPath $extractDir -Recurse -File | ForEach-Object {
      Normalize-RelPath ($_.FullName.Substring($extractDir.Length).TrimStart("\", "/"))
    }
  }

  $backupDir = Join-Path $root ("update_backups\" + $currentVersion + "_to_" + $manifest.version + "_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
  New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

  $copied = 0
  $skipped = 0
  foreach ($rel in $files) {
    $relNorm = Normalize-RelPath ([string]$rel)
    if ([string]::IsNullOrWhiteSpace($relNorm)) {
      continue
    }
    if (Is-ProtectedPath $relNorm $protectedFiles) {
      Write-Step "Skip protected: $relNorm"
      $skipped += 1
      continue
    }

    $src = Join-Path $extractDir ($relNorm -replace "/", "\")
    if (-not (Test-Path -LiteralPath $src)) {
      Write-Step "Missing in patch, skip: $relNorm"
      $skipped += 1
      continue
    }

    $dst = Join-Path $root ($relNorm -replace "/", "\")
    $dstParent = Split-Path -Parent $dst
    New-Item -ItemType Directory -Path $dstParent -Force | Out-Null

    if (Test-Path -LiteralPath $dst) {
      $backupPath = Join-Path $backupDir ($relNorm -replace "/", "\")
      New-Item -ItemType Directory -Path (Split-Path -Parent $backupPath) -Force | Out-Null
      Copy-Item -LiteralPath $dst -Destination $backupPath -Force
    }

    Copy-Item -LiteralPath $src -Destination $dst -Force
    Write-Step "Updated: $relNorm"
    $copied += 1
  }

  Set-Content -LiteralPath $localVersionPath -Value ([string]$manifest.version) -Encoding UTF8
  Write-Step "Done. Updated=$copied Skipped=$skipped Backup=$backupDir"
} catch {
  Write-Host "[RUNNER V2 Updater] Update failed:"
  Write-Host $_
  exit 1
}
