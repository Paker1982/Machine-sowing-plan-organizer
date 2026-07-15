Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path
$VenvDir = Join-Path $RepoRoot ".venv"
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Spec = Join-Path $ScriptDir "machine_sow.spec"
$BuildRoot = Join-Path $RepoRoot "build\windows"
$DistRoot = Join-Path $RepoRoot "dist"
$ReleaseName = "机播方案整理软件_V0.2.0_Windows_x64"
$ReleaseDir = Join-Path $DistRoot $ReleaseName
$ZipPath = Join-Path $DistRoot "$ReleaseName.zip"
$HashPath = Join-Path $DistRoot "${ReleaseName}_SHA256.txt"
$GuideSource = Join-Path $ScriptDir "普通用户使用说明.txt"
$GuideTarget = Join-Path $ReleaseDir "普通用户使用说明.txt"

if (-not (Test-Path -LiteralPath $Python)) {
    py -3.11 -m venv $VenvDir
}

$RuntimeCheck = @'
import platform
import struct
import sys

if sys.version_info[:2] != (3, 11):
    raise SystemExit(f"Python 3.11 required; current={platform.python_version()}")
if struct.calcsize("P") * 8 != 64 or not sys.maxsize > 2**32:
    raise SystemExit("64-bit Python required")
print(f"Build Python={platform.python_version()} x64; Is64BitProcess=True")
'@
$RuntimeCheck | & $Python -
if ($LASTEXITCODE -ne 0) { throw "Python 版本或架构检查失败。" }

$InstallTarget = "${RepoRoot}[dev,build]"
$InstallArgs = @("-m", "pip", "install", "-e", $InstallTarget)
& $Python @InstallArgs
if ($LASTEXITCODE -ne 0) { throw "当前项目及构建依赖安装失败。" }

$VersionCheck = @'
from importlib.metadata import version

expected = {
    "machine-sow": "0.2.0",
    "streamlit": "1.58.0",
    "pandas": "2.3.2",
    "openpyxl": "3.1.5",
    "pytest": "9.1.1",
    "pyinstaller": "6.21.0",
}
actual = {name: version(name) for name in expected}
if actual != expected:
    raise SystemExit(f"Dependency mismatch: {actual!r}")
print("Dependencies: " + ", ".join(f"{name}=={value}" for name, value in actual.items()))
'@
$VersionCheck | & $Python -
if ($LASTEXITCODE -ne 0) { throw "依赖精确版本检查失败。" }

foreach ($Path in @($BuildRoot, $ReleaseDir, $ZipPath, $HashPath)) {
    if (Test-Path -LiteralPath $Path) {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}
New-Item -ItemType Directory -Path $DistRoot -Force | Out-Null

& $Python -m PyInstaller --clean --noconfirm --workpath $BuildRoot --distpath $DistRoot $Spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败。" }

$MetadataDirs = @(
    Get-ChildItem -LiteralPath $ReleaseDir -Directory -Recurse |
        Where-Object { $_.Name -like "machine_sow-*.dist-info" }
)
if ($MetadataDirs.Count -ne 1) {
    throw "machine-sow 版本元数据目录数量异常：$($MetadataDirs.Count)"
}
$MetadataFile = Join-Path $MetadataDirs[0].FullName "METADATA"
if (-not (Test-Path -LiteralPath $MetadataFile)) {
    throw "冻结包缺少 machine-sow METADATA。"
}
$DirectUrl = Join-Path $MetadataDirs[0].FullName "direct_url.json"
if (Test-Path -LiteralPath $DirectUrl) {
    Remove-Item -LiteralPath $DirectUrl -Force
}

$StreamlitStaticRoot = Join-Path $ReleaseDir "_internal\streamlit\static"
$StreamlitIndex = Join-Path $StreamlitStaticRoot "index.html"
if (-not (Test-Path -LiteralPath $StreamlitIndex)) {
    throw "冻结包缺少 Streamlit 首页：$StreamlitIndex"
}
$IndexContent = Get-Content -LiteralPath $StreamlitIndex -Raw
if ($IndexContent -notmatch '<div id="root"></div>') {
    throw "Streamlit 首页缺少根节点。"
}
$StaticReferences = [regex]::Matches($IndexContent, '(?:src|href)="\./([^\"]+)"')
foreach ($Reference in $StaticReferences) {
    $RelativeReference = $Reference.Groups[1].Value.Replace("/", "\")
    $ReferencedPath = Join-Path $StreamlitStaticRoot $RelativeReference
    if (-not (Test-Path -LiteralPath $ReferencedPath)) {
        throw "冻结包缺少 Streamlit 首页引用资源：$RelativeReference"
    }
}

$ExePath = Join-Path $ReleaseDir "机播方案整理软件.exe"
$AcceptanceStdout = Join-Path $BuildRoot "frozen-homepage-acceptance.stdout.log"
$AcceptanceStderr = Join-Path $BuildRoot "frozen-homepage-acceptance.stderr.log"
$PreviousNoBrowser = [Environment]::GetEnvironmentVariable("MACHINE_SOW_NO_BROWSER", "Process")
$FrozenProcess = $null
try {
    [Environment]::SetEnvironmentVariable("MACHINE_SOW_NO_BROWSER", "1", "Process")
    $FrozenProcess = Start-Process -FilePath $ExePath -WorkingDirectory $ReleaseDir -WindowStyle Hidden -RedirectStandardOutput $AcceptanceStdout -RedirectStandardError $AcceptanceStderr -PassThru

    $PortDeadline = (Get-Date).AddSeconds(30)
    $Port = $null
    while ((Get-Date) -lt $PortDeadline -and $null -eq $Port -and -not $FrozenProcess.HasExited) {
        Start-Sleep -Milliseconds 200
        if (Test-Path -LiteralPath $AcceptanceStdout) {
            $LaunchOutput = Get-Content -LiteralPath $AcceptanceStdout -Raw -ErrorAction SilentlyContinue
            if ($LaunchOutput -match 'http://127\.0\.0\.1:(\d+)') {
                $Port = [int]$Matches[1]
            }
        }
    }
    if ($null -eq $Port) {
        $FailureOutput = Get-Content -LiteralPath $AcceptanceStdout, $AcceptanceStderr -Raw -ErrorAction SilentlyContinue
        throw "无法读取冻结软件监听端口。$FailureOutput"
    }

    $AcceptanceChecks = @(
        @{ Path = "/_stcore/health"; ContentType = "text/plain"; Marker = "ok" },
        @{ Path = "/"; ContentType = "text/html"; Marker = '<div id="root"></div>' },
        @{ Path = "/index.html"; ContentType = "text/html"; Marker = '<div id="root"></div>' }
    )
    foreach ($Check in $AcceptanceChecks) {
        $CheckDeadline = (Get-Date).AddSeconds(30)
        $Accepted = $false
        while ((Get-Date) -lt $CheckDeadline -and -not $Accepted -and -not $FrozenProcess.HasExited) {
            $Response = $null
            try {
                $Request = [System.Net.HttpWebRequest]::Create("http://127.0.0.1:$Port$($Check.Path)")
                $Request.Proxy = $null
                $Request.Timeout = 2000
                $Response = $Request.GetResponse()
                $Reader = New-Object System.IO.StreamReader($Response.GetResponseStream())
                try {
                    $Body = $Reader.ReadToEnd()
                } finally {
                    $Reader.Dispose()
                }
                $Accepted = [int]$Response.StatusCode -eq 200 -and $Response.ContentType.StartsWith($Check.ContentType) -and $Body.Contains($Check.Marker)
            } catch {
                Start-Sleep -Milliseconds 200
            } finally {
                if ($null -ne $Response) {
                    $Response.Dispose()
                }
            }
        }
        if (-not $Accepted) {
            throw "冻结软件页面验收失败：$($Check.Path)"
        }
    }
    Write-Output "冻结软件页面验收通过：http://127.0.0.1:$Port"
} finally {
    [Environment]::SetEnvironmentVariable("MACHINE_SOW_NO_BROWSER", $PreviousNoBrowser, "Process")
    if ($null -ne $FrozenProcess -and -not $FrozenProcess.HasExited) {
        Stop-Process -Id $FrozenProcess.Id -Force
        Wait-Process -Id $FrozenProcess.Id -ErrorAction SilentlyContinue
    }
}

Copy-Item -LiteralPath $GuideSource -Destination $GuideTarget

$ExpectedRootNames = @("机播方案整理软件.exe", "_internal", "普通用户使用说明.txt")
$ActualRootNames = @(Get-ChildItem -LiteralPath $ReleaseDir -Force | ForEach-Object { $_.Name })
$Unexpected = @(Compare-Object $ExpectedRootNames $ActualRootNames)
if ($Unexpected.Count -ne 0) {
    throw "发布包根目录不是锁定的三个项目：$($Unexpected | Out-String)"
}

Compress-Archive -LiteralPath $ReleaseDir -DestinationPath $ZipPath -CompressionLevel Optimal
$Hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath $HashPath -Value "$Hash  $($ReleaseName).zip" -Encoding utf8

Write-Output "发布目录：$ReleaseDir"
Write-Output "ZIP：$ZipPath"
Write-Output "SHA256：$Hash"
