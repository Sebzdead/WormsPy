@echo off
setlocal
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
set "WHEEL_ARG=%~1"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$appDir = $env:APP_DIR;" ^
  "$wheel = $env:WHEEL_ARG;" ^
  "if (-not $wheel) {" ^
  "  $roots = @($appDir, (Join-Path $env:USERPROFILE 'Downloads'), 'C:\Program Files\Teledyne\Spinnaker', 'C:\Program Files\FLIR Systems\Spinnaker') | Where-Object { Test-Path $_ };" ^
  "  $found = foreach ($r in $roots) { Get-ChildItem -Path $r -Recurse -Filter 'spinnaker_python*cp312*win_amd64.whl' -ErrorAction SilentlyContinue | Select-Object -First 1 };" ^
  "  $first = $found | Select-Object -First 1;" ^
  "  if ($first) { $wheel = $first.FullName; Write-Host \"Found wheel: $wheel\" }" ^
  "}" ^
  "if (-not $wheel) {" ^
  "  Write-Host 'Drag spinnaker_python-*-cp312-*-win_amd64.whl onto install-pyspin.bat, or paste its full path now:';" ^
  "  $wheel = (Read-Host 'Wheel path').Trim('\"', ' ');" ^
  "}" ^
  "if (-not $wheel -or -not (Test-Path -LiteralPath $wheel)) { throw \"Wheel not found: $wheel\" }" ^
  "$name = Split-Path $wheel -Leaf;" ^
  "if ($name -notmatch 'cp312' -or $name -notmatch 'win_amd64') {" ^
  "  throw \"Expected a Python 3.12 64-bit Windows wheel (*cp312*win_amd64.whl), got: $name\"" ^
  "}" ^
  "$destRoot = Join-Path $appDir 'pyspin';" ^
  "$destPkg = Join-Path $destRoot 'PySpin';" ^
  "if (Test-Path $destPkg) { Remove-Item -Recurse -Force $destPkg }" ^
  "New-Item -ItemType Directory -Force -Path $destRoot | Out-Null;" ^
  "Add-Type -AssemblyName System.IO.Compression.FileSystem;" ^
  "$zip = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $wheel).Path);" ^
  "try {" ^
  "  $entries = $zip.Entries | Where-Object { $_.FullName -like 'PySpin/*' -and -not $_.FullName.EndsWith('/') };" ^
  "  if (-not $entries) { throw 'No PySpin/ files found inside wheel.' }" ^
  "  foreach ($e in $entries) {" ^
  "    $out = Join-Path $destRoot ($e.FullName -replace '/', '\');" ^
  "    New-Item -ItemType Directory -Force -Path (Split-Path $out -Parent) | Out-Null;" ^
  "    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($e, $out, $true);" ^
  "  }" ^
  "  Write-Host \"Installed $($entries.Count) PySpin files to $destPkg\" -ForegroundColor Green;" ^
  "} finally { $zip.Dispose() }"

if errorlevel 1 (
  echo.
  echo PySpin installation failed. See the message above.
) else (
  echo.
  echo Done! You can now start wormspy.exe.
)
pause
