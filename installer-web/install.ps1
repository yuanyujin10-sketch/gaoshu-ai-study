param([string]$Dest)
$ErrorActionPreference = 'Stop'
if (-not $Dest) { $Dest = Join-Path $env:LOCALAPPDATA 'Programs\GaoshuAI' }

$url = if ($env:GAOSHU_SETUP_URL) { $env:GAOSHU_SETUP_URL } else { 'https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.0.2-local/GaoshuAI-Windows-Local-1.0.2.zip' }
$expected = if ($env:GAOSHU_SETUP_SHA256) { $env:GAOSHU_SETUP_SHA256.ToLower() } else { '0a792ce67b247084f074b5144ac8cbbadf1a30cad2bf5a5e50342a7ac172d8bc' }
$tmp = Join-Path $env:TEMP ('gaoshu-install-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$zip = Join-Path $tmp 'local.zip'
try {
    & curl.exe -L --fail --retry 3 --silent --show-error -o $zip $url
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
