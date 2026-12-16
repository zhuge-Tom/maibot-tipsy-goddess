param([ValidateSet('on','off','status','stop')][string]$Mode='status')
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$gameRoot=(Get-Content -LiteralPath "$root\game-path.txt" -Raw -Encoding UTF8).Trim()
$game=Join-Path $gameRoot 'PUKEY_GODDESS_SHOT_TRICK\Binaries\Win64'
$park="$root\parked"
$save="$env:USERPROFILE\AppData\LocalLow\AllianceArts\PUKEY_GODDESS_SHOT_TRICK"
$python=Join-Path (Split-Path -Parent $root) 'tipsy-goddess-mcp\.venv\Scripts\python.exe'
$flag="$root\stop.flag"
function Find-TipsyBridge {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {$_.CommandLine -like "*$root\bridge.py*"}
}
function Stop-TipsyBridge {
    Set-Content $flag 'stop' -Encoding ascii
    for($i=0;$i -lt 30;$i++){
        if(-not (Find-TipsyBridge)){break}
        Start-Sleep -Milliseconds 500
    }
    if(Find-TipsyBridge){throw '通道仍在关闭中，请稍后重试。'}
    Write-Host '联机通道已关闭。'
}
function Start-TipsyBridge {
    if(Find-TipsyBridge){Write-Host '本机连接程序已在运行。';return}
    if(Test-Path $flag){Remove-Item -LiteralPath $flag}
    $mutex.ReleaseMutex()
    & $python "$root\bridge.py"
    if($LASTEXITCODE){throw '联机已停止。检查密码和网络后可再次运行启用脚本。'}
}
function Move-TipsyParts($source,$target,$names) {
    $done=@()
    try {
        foreach($name in $names){
            if(Test-Path "$target\$name"){throw "目标已存在，停止移动 $name"}
            Move-Item -LiteralPath "$source\$name" -Destination "$target\$name"
            $done+=$name
        }
    }catch{
        foreach($name in $done){Move-Item -LiteralPath "$target\$name" -Destination "$source\$name"}
        throw
    }
}
$mutex=[Threading.Mutex]::new($false,'Local\MaiTipsyModSwitch')
if(-not $mutex.WaitOne(0)){throw '另一个切换程序在执行。'}
try{
    if($Mode -eq 'stop'){Stop-TipsyBridge;return}
    if(-not (Test-Path "$game\PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe")){throw '游戏目录不匹配。'}
    $on=Test-Path "$game\ue4ss\.maibot-tipsy"
    $location=if($on){$game}else{$park}
    if(-not (Test-Path "$location\ue4ss\.maibot-tipsy") -or (Get-FileHash -LiteralPath "$location\dwmapi.dll").Hash -ne (Get-Content "$root\loader.sha256" -Raw).Trim()){throw '加载器不匹配，已停止。'}
    if(-not $on -and ((Test-Path "$game\ue4ss") -or (Test-Path "$game\dwmapi.dll"))){throw '发现其他加载器，保留现场。'}
    if($Mode -eq 'status'){
        Write-Host "Mod 已启用 = $on"
        Write-Host "本机通道运行中 = $([bool](Find-TipsyBridge))"
        try{$h=Invoke-RestMethod -Uri 'http://127.0.0.1:47651/health' -TimeoutSec 2;Write-Host "游戏已连接 = $($h.bridge_connected)  女神已接管 = $($h.seats.goddess.engaged)"}catch{Write-Host '游戏服务未运行。'}
        return
    }
    if(($Mode -eq 'on') -ne $on){
        if(Get-Process -Name '*PUKEY*','*Bacchus*' -ErrorAction SilentlyContinue){throw '请先完全退出游戏，再切换。'}
        if(Test-Path "$env:LOCALAPPDATA\TipsyGoddessMCP\ipc\pb_save_guard_dirty.flag"){throw '发现未完成的纯对战存档保护，请先核对存档和自动备份。'}
    }
    if($Mode -eq 'on'){
        if(-not $on){
            if(Test-Path $save){
                $to="$root\backups\$(Get-Date -Format yyyyMMdd-HHmmss-fff)"
                Copy-Item -LiteralPath $save -Destination $to -Recurse
                foreach($f in (Get-ChildItem $save -File -Recurse)){
                    if((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath ($to+$f.FullName.Substring($save.Length))).Hash){throw '存档备份校验出错。'}
                }
                Write-Host "已备份存档 $to"
            }
            Move-TipsyParts $park $game @('ue4ss','dwmapi.dll')
        }
        Write-Host 'Mod 已启用。'
        Start-TipsyBridge
    }else{
        Stop-TipsyBridge
        if($on){Move-TipsyParts $game $park @('dwmapi.dll','ue4ss')}
        Write-Host '已还原原版，未覆盖当前存档。'
    }
}finally{try{$mutex.ReleaseMutex()}catch{};$mutex.Dispose()}
