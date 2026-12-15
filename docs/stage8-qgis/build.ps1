# Build maps/klojen-tahap8.qgz using local QGIS LTR Python (PyQGIS).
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
if (-not $QgisPython) { throw 'QGIS Python launcher tidak ditemukan.' }
Write-Output "QGIS Python: $QgisPython"
& $QgisPython -B (Join-Path $PSScriptRoot 'build.py')
exit $LASTEXITCODE
