[CmdletBinding()]
param([string]$Python, [string]$Codex)
$ErrorActionPreference = 'Stop'
$Venv = Join-Path $PSScriptRoot '.venv'
$Interpreter = Join-Path $Venv 'Scripts\python.exe'

function Test-FlexSimPython([string]$Path) {
    if (!$Path -or !(Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        & $Path -I -B -c 'import sys; sys.exit(not ((3,12) <= sys.version_info < (3,15) and sys.maxsize > 2**32))'
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Find-FlexSimPython {
    if ($Python) {
        if (Test-FlexSimPython $Python) { return (Resolve-Path -LiteralPath $Python).Path }
        throw 'Invalid -Python path. Specify 64-bit Python 3.12 through 3.14.'
    }
    $Paths = @(
        Get-Command python.exe,python3.exe -All -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\*' } |
            Select-Object -ExpandProperty Source
        "$env:USERPROFILE\anaconda3\python.exe"
        "$env:ProgramData\anaconda3\python.exe"
        'D:\anaconda\python.exe'
        foreach ($Version in '314','313','312') {
            "$env:LOCALAPPDATA\Programs\Python\Python$Version\python.exe"
            "$env:ProgramFiles\Python$Version\python.exe"
        }
    )
    foreach ($Path in $Paths) {
        if (Test-FlexSimPython $Path) { return $Path }
    }
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        foreach ($Version in '-3.14','-3.13','-3.12') {
            try {
                $Path = & py.exe $Version -I -B -c 'import sys; print(sys.executable)' 2>$null
                if (Test-FlexSimPython $Path) { return $Path }
            } catch { continue }
        }
    }
    throw '64-bit Python 3.12 through 3.14 was not found. Use install.ps1 -Python <path>.'
}

foreach ($Required in 'requirements.lock','scripts\configure.py','skills\flexsim\SKILL.md','run.py') {
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot $Required) -PathType Leaf)) {
        throw "Incomplete package. Missing $Required"
    }
}
if (!(Test-Path -LiteralPath $Venv)) {
    $Base = Find-FlexSimPython
    Write-Host "Creating $Venv with $Base"
    & $Base -I -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the project environment.' }
}
if (!(Test-Path -LiteralPath (Join-Path $Venv 'pyvenv.cfg') -PathType Leaf) -or
        !(Test-FlexSimPython $Interpreter)) {
    throw 'Existing .venv is incompatible. It has been preserved.'
}
& $Interpreter -I -c 'import sys, pathlib; sys.exit(sys.prefix == sys.base_prefix or pathlib.Path(sys.prefix) != pathlib.Path(sys.argv[1]))' $Venv
if ($LASTEXITCODE -ne 0) { throw 'Python is not using the project virtual environment.' }
& $Interpreter -I -m pip --isolated --require-virtualenv --disable-pip-version-check install --requirement (Join-Path $PSScriptRoot 'requirements.lock')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $Interpreter -I -m pip --isolated --disable-pip-version-check check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
$Options = @()
if ($Codex) { $Options = @('--codex', $Codex) }
& $Interpreter -I -X utf8 (Join-Path $PSScriptRoot 'scripts\configure.py') install @Options
if ($LASTEXITCODE -ne 0) { throw 'Could not configure Codex and FlexSim MCP.' }
& $Interpreter -X utf8 (Join-Path $PSScriptRoot 'run.py') doctor
exit $LASTEXITCODE
