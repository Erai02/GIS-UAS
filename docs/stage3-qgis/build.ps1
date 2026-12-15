# Run in a normal PowerShell session; this does not install software.
param([string]$QgisPython)
$ErrorActionPreference = 'Stop'
if (-not $QgisPython) {
    $roots = @(Get-ChildItem -Path "$env:ProgramFiles\QGIS*" -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | ForEach-Object FullName) + @('C:\OSGeo4W')
    foreach ($root in $roots) {
        foreach ($name in @('python-qgis-ltr.bat','python-qgis.bat')) {
            $candidate = Join-Path $root "bin\$name"
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $QgisPython = $candidate; break }
        }
        if ($QgisPython) { break }
    }
}
if (-not $QgisPython) { throw 'QGIS Python launcher not found. Finish setup or supply -QgisPython with its full path.' }
Write-Output "QGIS Python: $QgisPython"
& $QgisPython -B (Join-Path $PSScriptRoot 'build.py')
exit $LASTEXITCODE
