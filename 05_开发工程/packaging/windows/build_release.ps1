param([switch]$SkipInstall)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$Python = Join-Path (Split-Path -Parent $RepoRoot) ".venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $Python)) { throw "请先创建 Python 3.11 x64 .venv 并安装依赖。" }
if (-not $SkipInstall) {
    & $Python -m pip install -r (Join-Path $PSScriptRoot "build-tools-lock.txt")
    if ($LASTEXITCODE -ne 0) { throw "固定构建工具安装失败。" }
    & $Python -m pip install -r (Join-Path $PSScriptRoot "runtime-lock.txt")
    if ($LASTEXITCODE -ne 0) { throw "固定运行依赖安装失败。" }
    & $Python -m pip install --no-build-isolation -e "${RepoRoot}[dev,build]"
    if ($LASTEXITCODE -ne 0) { throw "依赖安装失败。" }
}
$Version = & $Python -I -B (Join-Path $RepoRoot "packaging/check_environment.py") windows
if ($LASTEXITCODE -ne 0) { throw "请检查构建环境、安装版本及源码路径。" }
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BuildRoot = Join-Path $RepoRoot "build/native-$Stamp"
$DistRoot = Join-Path $RepoRoot "dist/native-$Stamp"
$ReleaseName = "机播方案整理软件_V${Version}_Windows_x64"
$ReleaseDir = Join-Path $DistRoot $ReleaseName
New-Item -ItemType Directory -Path $BuildRoot,$DistRoot -Force | Out-Null
& $Python -m PyInstaller --noconfirm --clean --workpath $BuildRoot --distpath $DistRoot (Join-Path $PSScriptRoot "machine_sow.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败。" }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "普通用户使用说明.txt") -Destination $ReleaseDir
$Acceptance = Join-Path $BuildRoot "frozen-acceptance"
$ExePath = Join-Path $ReleaseDir "机播方案整理软件.exe"
$Frozen = Start-Process -FilePath $ExePath -ArgumentList @("--self-test", "`"$Acceptance`"") -WindowStyle Hidden -PassThru
if (-not $Frozen.WaitForExit(180000)) {
    Stop-Process -Id $Frozen.Id
    throw "冻结包验收超时。"
}
if ($Frozen.ExitCode -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $Acceptance "self-test.json"))) { throw "冻结包验收失败，请查看 $Acceptance" }
$Report = Get-Content -LiteralPath (Join-Path $Acceptance "self-test.json") -Raw -Encoding utf8 | ConvertFrom-Json
if ($Report.result -ne "PASS" -or -not $Report.frozen -or $Report.version -ne $Version) { throw "冻结包验收报告不通过。" }
Get-ChildItem -LiteralPath $ReleaseDir -Filter direct_url.json -Recurse | Remove-Item -Force
$ArchiveName = "Machine-sow-v${Version}-Windows-x64.zip"
$ZipPath = Join-Path $DistRoot $ArchiveName
Compress-Archive -LiteralPath $ReleaseDir -DestinationPath $ZipPath
& $Python -I -B (Join-Path $RepoRoot "tools/verify_release_archive.py") $ZipPath --runtime $ReleaseDir --report (Join-Path $BuildRoot "archive-check.json")
if ($LASTEXITCODE -ne 0) { throw "Windows ZIP 与自检目录不一致。" }
$Hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
$HashPath = "$ZipPath.sha256"
Set-Content -LiteralPath $HashPath -Value "$Hash  $ArchiveName" -Encoding utf8
[pscustomobject]@{ ReleaseDir=$ReleaseDir; ZipPath=$ZipPath; Hash=$Hash; Acceptance=$Acceptance } | ConvertTo-Json
