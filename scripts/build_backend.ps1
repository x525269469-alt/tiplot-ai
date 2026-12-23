$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$env:PYINSTALLER_CONFIG_DIR="$PWD\.work\pyinstaller"
& .venv\Scripts\python.exe -m PyInstaller --noconfirm --onedir --windowed --distpath backend --workpath .work/pybuild --specpath .work --collect-all gevent --collect-submodules engineio.async_drivers --collect-data pymavlink --hidden-import pymavlink.dialects.v20.ardupilotmega --hidden-import pymavlink.dialects.v10.ardupilotmega --hidden-import encodings.gbk --hidden-import encodings.gb18030 api/server.py
if ($LASTEXITCODE) {throw "Backend build failed"}
