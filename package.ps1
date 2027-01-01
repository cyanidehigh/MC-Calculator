param([string]$Python = "python")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $version = & $Python -B -c "import desktop_app as d; d.bundled_connect(); print(d.APP_VERSION, d.CONNECT_JAR)"
    if ($LASTEXITCODE) { throw "Connect bundle verification failed" }
    $app, $jar = $version.Split(' ')
    $name = "MCCalculator-$app-Windows-x64"
    $out = "dist/$name/MCCalculator"
    if (Test-Path $out) { throw "Move the previous build out of $out before rebuilding." }
    & $Python -m PyInstaller --windowed --onedir --noupx --name MCCalculator --log-level WARN --distpath "dist/$name" --workpath build --specpath build --exclude-module matplotlib --exclude-module scipy --exclude-module pandas --exclude-module IPython --exclude-module pytest --exclude-module tkinter desktop_app.py
    if ($LASTEXITCODE) { throw "Packaging failed" }
    foreach ($file in 'LICENSE','README.md','CHANGELOG.md','assets/logo.png',"companion-mods/$jar") {
        New-Item -ItemType Directory -Path (Split-Path "$out/$file") -Force | Out-Null
        Copy-Item -LiteralPath $file -Destination "$out/$file"
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory((Resolve-Path "dist/$name").Path, "$PSScriptRoot/dist/$name.zip")
    Get-FileHash "dist/$name.zip"
} finally {
    Pop-Location
}
