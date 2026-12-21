param([string]$Dest)
$ErrorActionPreference = 'Stop'
if (-not $Dest) { $Dest = Join-Path $env:LOCALAPPDATA 'Programs\GaoshuAI' }

$url = if ($env:GAOSHU_SETUP_URL) { $env:GAOSHU_SETUP_URL } else { 'https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.1.3-local/GaoshuAI-Windows-Local-1.1.3.zip' }
$expected = if ($env:GAOSHU_SETUP_SHA256) { $env:GAOSHU_SETUP_SHA256.ToLower() } else { '40e30c70fea101287279d83ad43c54abf37fb318f0963236433f5fde890677bd' }
function Get-DownloadProxy {
    if ($env:GAOSHU_SETUP_PROXY) { return $env:GAOSHU_SETUP_PROXY }
    try {
        $inet = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        if ([int]$inet.ProxyEnable -ne 1 -or -not $inet.ProxyServer) { return '' }
        $raw = [string]$inet.ProxyServer
        $candidate = ''
        foreach ($part in ($raw -split ';')) {
            if ($part -match '^https=(.+)$') { $candidate = $Matches[1]; break }
            if ($part -match '^http=(.+)$') { $candidate = $Matches[1] }
            if (-not $candidate -and $part -notmatch '=') { $candidate = $part }
        }
        if (-not $candidate) { return '' }
        if ($candidate -notmatch '^[a-zA-Z]+://') { $candidate = 'http://' + $candidate }
        return $candidate
    } catch {
        return ''
    }
}

$tmp = Join-Path $env:TEMP ('gaoshu-install-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$zip = Join-Path $tmp 'local.zip'
try {
    $curlArgs = @('-L', '--fail', '--retry', '3', '--silent', '--show-error', '--connect-timeout', '20', '-o', $zip, $url)
    $proxy = Get-DownloadProxy
    if ($proxy) { $curlArgs = @('--proxy', $proxy) + $curlArgs }
    & curl.exe @curlArgs
    if ($LASTEXITCODE -ne 0) { throw '下载本地版失败' }
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $expected) { throw '下载文件校验失败' }
    & tar.exe -xf $zip -C $tmp
    if ($LASTEXITCODE -ne 0) { throw '解压本地版失败' }
    $src = Join-Path $tmp 'GaoshuAI'
    if (-not (Test-Path (Join-Path $src 'GaoshuAI.exe'))) { throw '安装内容不完整' }
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    Copy-Item (Join-Path $src '*') $Dest -Recurse -Force
    Write-Output '安装完成'
} catch {
    Write-Output ('安装失败: ' + $_.Exception.Message)
    Start-Sleep -Seconds 6
    exit 1
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
