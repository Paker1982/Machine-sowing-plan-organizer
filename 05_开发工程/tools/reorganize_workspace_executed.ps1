# 此脚本为已执行的迁移记录。路径已改变，禁止重复执行。
throw '此迁移已经完成；请查阅整理记录，不要重复运行。'
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Base = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$Record = Join-Path $Base '03_试运行报告/整理记录'
New-Item -ItemType Directory -Path $Record -Force | Out-Null
$Excluded = @('.git','.venv','.agents','.codex','.worktrees','.pytest_cache','03_试运行报告','reorganize_workspace.ps1')
$Files = [System.Collections.Generic.List[object]]::new()
$Issues = [System.Collections.Generic.List[object]]::new()
$Moves = [System.Collections.Generic.List[object]]::new()
function Scan-Files([string]$Path) {
    try { $children = @(Get-ChildItem -LiteralPath $Path -Force -ErrorAction Stop) }
    catch { $Issues.Add([pscustomobject]@{Path=$Path;Reason=$_.Exception.Message}); return }
    foreach ($item in $children) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { $Issues.Add([pscustomobject]@{Path=$item.FullName;Reason='链接保留原位'}); continue }
        if ($item.PSIsContainer) { Scan-Files $item.FullName }
        else {
            try { $hash=(Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash; $Files.Add([pscustomobject]@{Original=$item.FullName.Substring($Base.Length+1);Bytes=$item.Length;SHA256=$hash;Final=$null}) }
            catch { $Issues.Add([pscustomobject]@{Path=$item.FullName;Reason=$_.Exception.Message}) }
        }
    }
}
foreach ($item in @(Get-ChildItem -LiteralPath $Base -Force)) {
    if ($Excluded -contains $item.Name) { continue }
    if ($item.PSIsContainer) { Scan-Files $item.FullName }
    else { $Files.Add([pscustomobject]@{Original=$item.Name;Bytes=$item.Length;SHA256=(Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash;Final=$null}) }
}
$Files | Export-Csv -LiteralPath (Join-Path $Record '迁移前文件清单.csv') -NoTypeInformation -Encoding utf8BOM
$Issues | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $Record '读取例外.json') -Encoding utf8
Write-Output "Inventoried $($Files.Count) files; $($Issues.Count) exceptions."
function Move-Safe([string]$From,[string]$To) {
    $source=[IO.Path]::GetFullPath((Join-Path $Base $From)); $dest=[IO.Path]::GetFullPath((Join-Path $Base $To))
    foreach ($candidate in @($source,$dest)) { if (-not $candidate.StartsWith($Base+'\',[StringComparison]::OrdinalIgnoreCase)) { throw "路径超出项目: $candidate" } }
    if (-not (Test-Path -LiteralPath $source)) { return }
    if (Test-Path -LiteralPath $dest) { throw "拒绝覆盖目标: $dest" }
    if (@($Issues | Where-Object { $_.Path -eq $source -or $_.Path.StartsWith($source+'\',[StringComparison]::OrdinalIgnoreCase) }).Count) { Write-Output "Preserved unreadable source: $From"; return }
    New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force | Out-Null
    Move-Item -LiteralPath $source -Destination $dest -ErrorAction Stop
    $Moves.Add([pscustomobject]@{From=$From;To=$To})
    $Moves | Export-Csv -LiteralPath (Join-Path $Record '目录迁移映射.csv') -NoTypeInformation -Encoding utf8BOM
}
Move-Safe '00_最终交付_打开这里/03_原生桌面_V0.3.0' '01_当前软件_V0.3.0'
Move-Safe '软件著作权申请资料/正式资料' '02_软著申请材料_可编辑'
Move-Safe '00_最终交付_打开这里/02_软件著作权申请文件_刘禹林' '02_软著申请材料_可编辑/配套申请材料_历史版本'
Move-Safe '00_最终交付_打开这里' '99_历史归档/旧版交付目录'
Move-Safe '软件著作权申请资料' '99_历史归档/软著制作过程与旧稿'
Move-Safe '软件重构指导文件' '04_项目资料/重构指导文件'
Move-Safe 'local/samples' '04_项目资料/真实样表'
Move-Safe 'local/qa' '99_历史归档/历史测试记录'
foreach ($item in @(Get-ChildItem -LiteralPath (Join-Path $Base 'local/legal/software-copyright') -Force)) {
    Move-Safe ('local/legal/software-copyright/'+$item.Name) ('99_历史归档/历史软著本地副本/'+$item.Name)
}
Move-Safe 'build' '99_历史归档/构建中间文件'
Move-Safe 'dist' '99_历史归档/历次发布构建'
Move-Safe 'tmp' '99_历史归档/临时制作文件'
foreach ($name in @('src','tests','packaging','docs','pyproject.toml','machine_sowing_plan_generator.py')) { Move-Safe $name ('05_开发工程/'+$name) }
Move-Safe 'README.md' '99_历史归档/整理前导航/README.md'
Move-Safe 'PROJECT_MEMORY.md' '99_历史归档/整理前导航/PROJECT_MEMORY.md'
Move-Safe '01_项目导航_日志在这里.md' '99_历史归档/整理前导航/01_项目导航_日志在这里.md'
foreach ($item in @(Get-ChildItem -LiteralPath (Join-Path $Base '05_开发工程/docs') -Recurse -File)) {
    $rel=$item.FullName.Substring((Join-Path $Base '05_开发工程/docs').Length+1)
    if ($item.Name -match '2026-09-16|V0.3.0') { continue }
    Move-Safe ('05_开发工程/docs/'+$rel) ('99_历史归档/历史项目文档/'+$rel)
}
Move-Safe '05_开发工程/packaging/windows/legacy-v0.2' '99_历史归档/旧版打包配置/legacy-v0.2'
foreach ($entry in $Files) {
    $path=$entry.Original.Replace('/','\')
    foreach ($m in $Moves) {
        $from=$m.From.Replace('/','\');$to=$m.To.Replace('/','\')
        if ($path -eq $from) { $path=$to }
        elseif ($path.StartsWith($from+'\',[StringComparison]::OrdinalIgnoreCase)) { $path=$to+$path.Substring($from.Length) }
    }
    $entry.Final=$path
    $target=Join-Path $Base $path
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw "迁移后文件缺失: $path" }
    if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $entry.SHA256) { throw "迁移后校验不符: $path" }
}
$Files | Export-Csv -LiteralPath (Join-Path $Record '迁移后逐文件校验.csv') -NoTypeInformation -Encoding utf8BOM
[pscustomobject]@{Files=$Files.Count;Bytes=($Files|Measure-Object Bytes -Sum).Sum;Operations=$Moves.Count;Exceptions=$Issues.Count;AllReadableFilesVerified=$true;ExcludedTechnicalDirectories=$Excluded;Time=(Get-Date -Format o)} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $Record '迁移核对结果.json') -Encoding utf8
Write-Output "Verified $($Files.Count) files after $($Moves.Count) moves."
