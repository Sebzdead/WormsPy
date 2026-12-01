param(
    [switch]$BundlePySpin,
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$uvBin = Join-Path $env:USERPROFILE ".local\bin"
if (Test-Path $uvBin) {
    $env:Path = "$uvBin;$env:Path"
}

Push-Location $repoRoot
try {
    $pyproject = Get-Content (Join-Path $repoRoot "pyproject.toml") -Raw
    if ($pyproject -match 'version\s*=\s*"([^"]+)"') {
        $version = $Matches[1]
    } else {
        throw "Could not determine version from pyproject.toml"
    }

    $env:WORMSPY_BUNDLE_PYSPIN = if ($BundlePySpin) { "1" } else { "0" }
    Write-Host "Building WormsPy $version (BundlePySpin=$BundlePySpin)..."
    uv run --no-sync pyinstaller --clean --noconfirm packaging/wormspy.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }

    $distDir = Join-Path $repoRoot "dist\WormsPy"
    $configDir = Join-Path $distDir "config"
    New-Item -ItemType Directory -Force -Path $configDir | Out-Null

    Copy-Item (Join-Path $repoRoot "config\rig.example.toml") (Join-Path $configDir "rig.example.toml") -Force
    Copy-Item (Join-Path $repoRoot "LICENSE.txt") (Join-Path $distDir "LICENSE.txt") -Force
    Copy-Item (Join-Path $repoRoot "packaging\README-RELEASE.txt") (Join-Path $distDir "README-RELEASE.txt") -Force
    Copy-Item (Join-Path $repoRoot "packaging\install-pyspin.bat") (Join-Path $distDir "install-pyspin.bat") -Force

    $bundledPySpin = Join-Path $distDir "_internal\PySpin"
    if (-not $BundlePySpin -and (Test-Path $bundledPySpin)) {
        throw "MIT-clean build unexpectedly contains _internal\PySpin!"
    }

    if (-not $SkipZip) {
        $suffix = if ($BundlePySpin) { "win64-with-pyspin" } else { "win64" }
        $zipPath = Join-Path $repoRoot "dist\WormsPy-$version-$suffix.zip"
        if (Test-Path $zipPath) {
            Remove-Item -Force $zipPath
        }
        Compress-Archive -Path $distDir -DestinationPath $zipPath -CompressionLevel Optimal
        Write-Host "Created release archive: $zipPath" -ForegroundColor Green
    }
} finally {
    Remove-Item Env:WORMSPY_BUNDLE_PYSPIN -ErrorAction SilentlyContinue
    Pop-Location
}
