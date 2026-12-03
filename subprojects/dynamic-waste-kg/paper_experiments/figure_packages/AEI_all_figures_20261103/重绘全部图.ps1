param([string]$Python = "python")
$ErrorActionPreference = "Stop"
& $Python -X utf8 (Join-Path $PSScriptRoot "run_all.py")
if ($LASTEXITCODE -ne 0) { throw "Some figure renders failed; see verification logs." }
