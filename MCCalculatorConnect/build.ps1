param([Parameter(Mandatory)][string]$Libraries)
$ErrorActionPreference = 'Stop'
$jars = Get-ChildItem -LiteralPath $Libraries -Recurse -Filter *.jar |
    Where-Object { $_.Length -gt 1000 -and $_.Name -match '1\.20\.1-47\.4\.29|^eventbus-6\.|^client-1\.20\.1-20230612\.114412-srg|^brigadier-1\.1\.8|^mergetool-1\.1\.5-api' } |
    Sort-Object Name -Descending
$classes = Join-Path $PSScriptRoot 'build/classes'
New-Item -ItemType Directory -Force -Path $classes | Out-Null
$sources = Get-ChildItem "$PSScriptRoot/src/main/java/mccalculatorconnect/*.java"
javac --release 17 -proc:none -cp ($jars.FullName -join [IO.Path]::PathSeparator) -d $classes $sources.FullName
if ($LASTEXITCODE) { throw 'Compilation failed' }
jar --create --file "$PSScriptRoot/build/MCCalculatorConnect-1.20.1-forge-0.1.1.jar" -C $classes mccalculatorconnect -C "$PSScriptRoot/src/main/resources" .
if ($LASTEXITCODE) { throw 'Packaging failed' }
