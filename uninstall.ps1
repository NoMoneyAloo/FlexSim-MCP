[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$Interpreter = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $Interpreter -PathType Leaf)) {
    throw 'Missing project Python. Run scripts\configure.py uninstall with Python 3.12 or newer.'
}
& $Interpreter -I -X utf8 (Join-Path $PSScriptRoot 'scripts\configure.py') uninstall
exit $LASTEXITCODE
