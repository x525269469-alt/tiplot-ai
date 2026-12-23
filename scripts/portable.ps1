$ErrorActionPreference="Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$dest="dist\TiPlot AI API"
$runtime=".work\runtime"
if (!(Test-Path "$runtime\electron.exe")) { $runtime="node_modules\electron\dist" }
if (!(Test-Path "$runtime\electron.exe") -or !(Test-Path "backend\server\server.exe") -or !(Test-Path "build\index.html")){throw "Build backend and frontend first"}
New-Item -ItemType Directory -Force "$dest\resources\app\public","$dest\resources\api" | Out-Null
Get-ChildItem $runtime | Where-Object Name -ne 'electron.exe' | Copy-Item -Destination $dest -Force -Recurse
Copy-Item "$runtime\electron.exe" "$dest\TiPlot AI API.exe" -Force
Copy-Item public/electron.js,public/preload.js "$dest\resources\app\public" -Force
Copy-Item package.json,LICENSE.md "$dest\resources\app" -Force
Copy-Item build "$dest\resources\app" -Recurse -Force
Copy-Item obj "$dest\resources" -Recurse -Force
Copy-Item backend/server "$dest\resources\api" -Recurse -Force
Copy-Item README.md,RADEME.md,TEST_REPORT.md,LICENSE.md,examples "$dest" -Recurse -Force
if (!(Test-Path "$dest\api_config.json")) {
    Copy-Item api/ai/api_config.example.json "$dest\api_config.json"
}
