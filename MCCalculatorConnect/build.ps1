param([Parameter(Mandatory)][string]$Libraries, [Parameter(Mandatory)][string]$Jei)
$ErrorActionPreference = 'Stop'
$jars = Get-ChildItem -LiteralPath $Libraries -Recurse -Filter *.jar |
    Where-Object { $_.Length -gt 1000 -and $_.Name -match '1\.20\.1-47\.4\.29|^eventbus-6\.|^client-1\.20\.1-20230612\.114412-srg|^brigadier-1\.1\.8|^mergetool-1\.1\.5-api' } |
    Sort-Object Name -Descending
$classes = Join-Path $PSScriptRoot ('build/classes-' + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $classes | Out-Null
$sources = Get-ChildItem "$PSScriptRoot/src/main/java/mccalculatorconnect/*.java"
$gson = Get-ChildItem -LiteralPath $Libraries -Recurse -Filter gson-2.10.1.jar | Select-Object -First 1
$cp = (@($Jei, $gson.FullName) + $jars.FullName) -join [IO.Path]::PathSeparator
javac --release 17 -proc:none -cp $cp -d $classes $sources.FullName
if ($LASTEXITCODE) { throw 'Compilation failed' }
jar --create --file "$PSScriptRoot/build/MCCalculatorConnect-1.20.1-forge-0.4.0.jar" -C $classes mccalculatorconnect -C "$PSScriptRoot/src/main/resources" .
if ($LASTEXITCODE) { throw 'Packaging failed' }
