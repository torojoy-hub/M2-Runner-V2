# -*- coding: utf-8 -*-
# Build m2_attack_dll2.dll (audit-fix). Auto-finds MSVC via vswhere + vcvarsall x86.
# Usage: double-click "一键编译DLL.bat" at repo root, or:
#   powershell -ExecutionPolicy Bypass -File tools\build_dll_easy.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$DllDir = Join-Path $Root "m2_attack_dll"
$OutDll = Join-Path $DllDir "m2_attack_dll2.dll"
$Bat = Join-Path $DllDir "build_audit_fix.bat"

function Write-Step([string]$msg) {
    Write-Host ""
    Write-Host ">>> $msg" -ForegroundColor Cyan
}

function Find-VcVarsAll {
    $candidates = @()

    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path -LiteralPath $vswhere) {
        $installs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null
        if (-not $installs) {
            $installs = & $vswhere -latest -products * -property installationPath 2>$null
        }
        foreach ($inst in @($installs)) {
            if ($inst) {
                $p = Join-Path $inst "VC\Auxiliary\Build\vcvarsall.bat"
                if (Test-Path -LiteralPath $p) { $candidates += $p }
            }
        }
    }

    $fixed = @(
        "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat",
        "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat",
        "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat",
        "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat",
        "C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat",
        "C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
    )
    foreach ($p in $fixed) {
        if ((Test-Path -LiteralPath $p) -and ($candidates -notcontains $p)) { $candidates += $p }
    }

    $roots = @(
        "C:\Program Files\Microsoft Visual Studio",
        "C:\Program Files (x86)\Microsoft Visual Studio"
    )
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        Get-ChildItem -Path $root -Filter "vcvarsall.bat" -Recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\VC\\Auxiliary\\Build\\vcvarsall\.bat$" } |
            ForEach-Object {
                if ($candidates -notcontains $_.FullName) { $candidates += $_.FullName }
            }
    }

    return ,$candidates
}

function Invoke-MsvcBuild([string]$VcVars) {
    $logFile = Join-Path $DllDir "build_msvc_last.log"
    $clCmd = @(
        "call `"$VcVars`" x86",
        'if errorlevel 1 call "' + $VcVars + '" x86_native',
        'where cl.exe >nul 2>&1',
        'if errorlevel 1 exit /b 2',
        "cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll2.dll /link /DEF:m2_attack_dll.def user32.lib advapi32.lib > build_msvc_last.log 2>&1",
        'if errorlevel 1 exit /b 1',
        'if not exist m2_attack_dll2.dll exit /b 1',
        'del /q m2_attack_dll.obj m2_attack_dll2.exp m2_attack_dll2.lib 2>nul',
        'exit /b 0'
    ) -join ' && '

    $proc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $clCmd -WorkingDirectory $DllDir -Wait -PassThru -NoNewWindow
    if ($proc.ExitCode -ne 0 -and (Test-Path -LiteralPath $logFile)) {
        Write-Host "--- cl.exe log ($logFile) ---" -ForegroundColor DarkYellow
        Get-Content -LiteralPath $logFile -ErrorAction SilentlyContinue | Select-Object -Last 40 | ForEach-Object { Write-Host $_ }
    }
    return $proc.ExitCode
}

function Try-Build {
    if (Get-Command cl.exe -ErrorAction SilentlyContinue) {
        Write-Step "cl.exe already in PATH, building ..."
        $proc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "`"$Bat`"" -WorkingDirectory $DllDir -Wait -PassThru -NoNewWindow
        return ($proc.ExitCode -eq 0 -and (Test-Path -LiteralPath $OutDll))
    }

    $vcvarsList = Find-VcVarsAll
    if ($vcvarsList.Count -eq 0) {
        Write-Host "vcvarsall.bat not found (MSVC C++ workload may be missing)." -ForegroundColor Yellow
        return $false
    }

    foreach ($vc in $vcvarsList) {
        Write-Step "MSVC x86 env: $vc"
        $code = Invoke-MsvcBuild -VcVars $vc
        if ($code -eq 0 -and (Test-Path -LiteralPath $OutDll)) {
            return $true
        }
        if ($code -eq 2) {
            Write-Host "  cl.exe not available after vcvars (install C++ x86/x64 tools)." -ForegroundColor DarkYellow
        } else {
            Write-Host "  compile failed (exit $code)." -ForegroundColor DarkYellow
        }
    }
    return $false
}

function Install-BuildTools {
    Write-Step "Installing VS 2022 Build Tools (C++ workload) ..."
    Write-Host "Admin prompt may appear. When done, run this script again."
    $override = '--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host "winget not found. Install C++ Build Tools from visualstudio.microsoft.com" -ForegroundColor Yellow
        return $false
    }
    & winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-package-agreements --accept-source-agreements --override $override
    return ($LASTEXITCODE -eq 0)
}

Write-Host "========================================" -ForegroundColor Green
Write-Host "  Runner V2 - Build m2_attack_dll2.dll" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green

if (-not (Test-Path -LiteralPath (Join-Path $DllDir "m2_attack_dll.c"))) {
    Write-Host "Missing source: $DllDir\m2_attack_dll.c" -ForegroundColor Red
    exit 1
}

if (Try-Build) {
    $size = (Get-Item -LiteralPath $OutDll).Length
    Write-Host ""
    Write-Host "SUCCESS: $OutDll ($size bytes)" -ForegroundColor Green
    Write-Host "Next: fully exit game + Runner, then start Runner again."
    exit 0
}

Write-Host ""
Write-Host "Build failed." -ForegroundColor Yellow
Write-Host ""
Write-Host "If you already have MSVC, try this (most reliable):" -ForegroundColor White
Write-Host "  Start Menu -> search: x86 Native Tools Command Prompt for VS"
Write-Host "  cd `"$DllDir`""
Write-Host "  build_audit_fix.bat"
Write-Host ""
Write-Host "Or install missing C++ workload in Visual Studio Installer:"
Write-Host "  MSVC v143 + Windows SDK + C++ x86/x64 build tools"
Write-Host ""
$choice = Read-Host "Install Build Tools via winget? [y/N]"
if ($choice -match '^[yY]') {
    if (Install-BuildTools) {
        Write-Step "Retrying build ..."
        if (Try-Build) {
            Write-Host "SUCCESS: $OutDll" -ForegroundColor Green
            exit 0
        }
    }
}
exit 1
