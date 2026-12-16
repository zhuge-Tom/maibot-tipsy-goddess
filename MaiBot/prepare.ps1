param(
    [Parameter(Mandatory=$true)][string]$GameRoot,
    [string]$ZipPath=''
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$mod=Join-Path (Split-Path $root -Parent) 'tipsy-goddess-mcp'
$relative='PUKEY_GODDESS_SHOT_TRICK\Binaries\Win64'
$GameRoot=(Resolve-Path -LiteralPath $GameRoot).Path
$game=Join-Path $GameRoot $relative
$exe='PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe'
if(-not (Test-Path -LiteralPath "$game\$exe")){throw '游戏路径应指向 Steam 游戏根目录。'}
if(-not (Test-Path -LiteralPath "$mod\scripts\ue4ss_setup\deploy_mod.ps1")){throw '请先在仓库根目录运行 git submodule update --init。'}
if(Get-Process -Name '*PUKEY*','*Bacchus*' -ErrorAction SilentlyContinue){throw '请先退出游戏。'}
if((Test-Path "$game\ue4ss") -or (Test-Path "$game\dwmapi.dll") -or (Test-Path "$root\parked")){throw '检测到已安装的加载器或准备好的 Mod，未覆盖任何文件。'}
if([IO.Path]::GetPathRoot($game) -ne [IO.Path]::GetPathRoot($root)){throw '请把仓库放到和游戏相同的盘，方便安全切换目录。'}
Push-Location $mod
try {
    & uv sync --locked --extra dev --python 3.12
    if($LASTEXITCODE){throw 'Mod 依赖安装失败。'}
    & uv pip install --python "$mod\.venv\Scripts\python.exe" 'paramiko>=3.5,<6'
    if($LASTEXITCODE){throw 'SSH 客户端依赖安装失败。'}
} finally {Pop-Location}
if(-not $ZipPath){
    $ZipPath="$root\loader.zip"
    if(-not (Test-Path $ZipPath)){
        $url='https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental2/UE4SS_v4.0.0-37-ge88ee20e.zip'
        Invoke-WebRequest -Uri $url -OutFile $ZipPath -UseBasicParsing
    }
}
$ZipPath=(Resolve-Path -LiteralPath $ZipPath).Path
if((Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash -ne 'BD875520775DF2E7417F3CEEC6A89BF70DCEC8391BE4560EE84BD2F7E73C6FFE'){throw 'UE4SS 版本或校验值不匹配，已停止。'}
# 独立暂存，原游戏在用户运行启用脚本前维持原状。上游安装器只检查此文件名是否存在。
$stage=Join-Path "$root\stage" ([guid]::NewGuid().ToString('N'))
$bin=Join-Path $stage $relative
New-Item -ItemType Directory -Path $bin -Force | Out-Null
New-Item -ItemType File -Path "$bin\$exe" | Out-Null
& "$mod\scripts\ue4ss_setup\install_ue4ss.ps1" -GameRoot $stage -ZipPath $ZipPath
& "$mod\scripts\ue4ss_setup\deploy_mod.ps1" -GameRoot $stage
Remove-Item -LiteralPath "$bin\$exe"
$vbs="$bin\ue4ss\Mods\TipsyGoddessMCP\bin\start_mcp.vbs"
$launch=[IO.File]::ReadAllText($vbs).Replace($bin,$game)
if(-not $launch.Contains($game)){throw '无法修正 MCP 启动路径。'}
[IO.File]::WriteAllText($vbs,$launch,[Text.Encoding]::Unicode)
Set-Content "$bin\ue4ss\.maibot-tipsy" 'tipsy-goddess' -Encoding ascii
(Get-FileHash "$bin\dwmapi.dll").Hash | Set-Content "$root\loader.sha256" -Encoding ascii
$GameRoot | Set-Content "$root\game-path.txt" -Encoding utf8
if(-not (Test-Path "$root\client.toml")){Copy-Item -LiteralPath "$root\client.example.toml" -Destination "$root\client.toml"}
Move-Item -LiteralPath $bin -Destination "$root\parked"
Write-Host '准备完成。请填写 MaiBot\client.toml，再运行 1-启用Mod和联机.cmd。'
