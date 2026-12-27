param(
  [Parameter(Mandatory = $true)][string]$Version,
  [string]$ZipPath = "",
  [string]$ExpectedSha256 = "",
  [string]$Proxy = "",
  [string]$HostBase = "https://viberteach.com",
  [string]$InstallerAsset = "",
  [string]$InstallerUrl = "",
  [string]$ExpectedSetupSha256 = "",
  [long]$ExpectedSetupSize = 0,
  [switch]$SkipGitHub,
  [switch]$SkipPayload
)

$ErrorActionPreference = "Stop"
$norm = $Version.Trim().TrimStart("v")
$tag = "v$norm-local"
$asset = if ($InstallerAsset) { $InstallerAsset.Trim() } else { "GaoshuAI-Setup-$norm.exe" }
$zipAsset = "GaoshuAI-Windows-Local-$norm.zip"
$payloadAsset = "GaoshuAI-InstallerPayload-$norm.zip"
$repoAsset = "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/$tag/$asset"
$repoZipAsset = "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/$tag/$zipAsset"
$repoPayloadAsset = "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/$tag/$payloadAsset"
$results = [System.Collections.Generic.List[object]]::new()

function Add-Result {
  param([string]$Name, [bool]$Pass, [string]$Detail)
  $results.Add([pscustomobject]@{ Name = $Name; Pass = $Pass; Detail = $Detail })
  $state = if ($Pass) { "PASS" } else { "FAIL" }
  Write-Host ("[{0}] {1}: {2}" -f $state, $Name, $Detail)
}

function Web-Request {
  param([string]$Url, [string]$Method = "Get")
  $webArgs = @{ Uri = $Url; Method = $Method; UseBasicParsing = $true; TimeoutSec = 40 }
  if ($Proxy) { $webArgs.Proxy = $Proxy }
  Invoke-WebRequest @webArgs
}

function Curl-Result {
  param([string]$Url, [switch]$Follow, [switch]$Head)
  $curlArgs = @("-sS", "-o", "NUL", "-w", "%{http_code}|%{redirect_url}", "--max-time", "90", "--http1.1", "--retry", "3", "--retry-delay", "2", "--retry-all-errors")
  if ($Follow) { $curlArgs += "-L" }
  if ($Head) { $curlArgs += "-I" }
  if ($Proxy) { $curlArgs += @("--proxy", $Proxy) }
  $curlArgs += $Url
  $out = (& curl.exe @curlArgs 2>$null | Out-String).Trim()
  $parts = $out -split "\|", 2
  [pscustomobject]@{
    Code = if ($parts.Count -ge 1) { $parts[0] } else { "" }
    Location = if ($parts.Count -ge 2) { $parts[1] } else { "" }
  }
}

try {
  $base = $HostBase.TrimEnd("/")
  $expectedSetupUrl = if ($InstallerUrl) { $InstallerUrl.Trim() } else { "$base/downloads/$asset" }
  # 更新弹窗统一走稳定的 latest 跳转，下载时拿当时最新安装包；
  # 同时兼容还没有切换稳定链接的旧发布。
  $stableUpdateUrl = "$base/download/windows"

  $intro = Web-Request "$base/intro"
  $introOk = $intro.Content.Contains($expectedSetupUrl) -or $intro.Content.Contains($stableUpdateUrl) -or $intro.Content.Contains("/download/windows")
  $releasePattern = 'https://github\.com/[^"''\s<]+/releases/download/[^"''\s<]+'
  $issueLinks = [regex]::Matches($intro.Content, $releasePattern) |
    ForEach-Object { $_.Value } | Sort-Object -Unique
  $badLinks = @($issueLinks | Where-Object { $_ -ne $repoAsset })
  Add-Result "官网 /intro 下载链接" $introOk ("期望链接或 /download/windows 存在；页面 Release 链接数=" + $issueLinks.Count + "，非当前版本=" + $badLinks.Count)

  # /download/windows 现在是选择页：GitHub + 小主机两个入口，不再直接 302 到安装包。
  $download = Curl-Result "$base/download/windows"
  $downloadOk = $false
  $downloadDetail = "code=" + $download.Code + " location=" + $download.Location
  if ($download.Code -eq "200") {
    $downloadPage = Web-Request "$base/download/windows"
    $hasGithub = $downloadPage.Content.Contains($repoAsset)
    $hasHost = $downloadPage.Content.Contains($expectedSetupUrl)
    $downloadOk = $hasGithub -and $hasHost
    $downloadDetail = "code=200 github=" + $hasGithub + " host=" + $hasHost
  }
  Add-Result "官网 /download/windows" $downloadOk $downloadDetail

  $update = Web-Request "$base/api/client/update" | Select-Object -ExpandProperty Content | ConvertFrom-Json
  $updateOk = ($update.update.version -eq $norm) -and (($update.update.download_url -eq $expectedSetupUrl) -or ($update.update.download_url -eq $stableUpdateUrl))
  Add-Result "官网 /api/client/update" $updateOk ("version=" + $update.update.version + " url=" + $update.update.download_url)
  $mirrors = @($update.update.mirrors)
  $mirrorOk = ($mirrors.Count -ge 2) -and ($mirrors[0].name -eq "github") -and ($mirrors[$mirrors.Count - 1].name -eq "viberteach")
  $manifestHashOk = ($update.update.sha256 -match '^[0-9a-f]{64}$') -and ($update.update.size -gt 0)
  if ($ExpectedSetupSha256) { $manifestHashOk = $manifestHashOk -and ($update.update.sha256 -ieq $ExpectedSetupSha256.Trim()) }
  if ($ExpectedSetupSize -gt 0) { $manifestHashOk = $manifestHashOk -and ($update.update.size -eq $ExpectedSetupSize) }
  Add-Result "官网 /api/client/update 镜像清单" ($mirrorOk -and $manifestHashOk) ("mirrors=" + (($mirrors | ForEach-Object { $_.name }) -join ",") + " sha256=" + $update.update.sha256 + " size=" + $update.update.size)

  $uiLocalMetaPath = Join-Path $PSScriptRoot "..\app\static\ui-version.json"
  $uiLocalAppPath = Join-Path $PSScriptRoot "..\app\static\app.js"
  $uiLocalVersion = (Get-Content $uiLocalMetaPath -Raw | ConvertFrom-Json).version
  $uiLocalHash = (Get-FileHash $uiLocalAppPath -Algorithm SHA256).Hash.ToLower()
  $uiRemote = Web-Request "$base/static/updates/windows-ui.json" | Select-Object -ExpandProperty Content | ConvertFrom-Json
  $uiOk = ($uiRemote.version -eq $uiLocalVersion) -and ($uiRemote.files.'app.js'.sha256.ToLower() -eq $uiLocalHash)
  Add-Result "官网 windows-ui.json" $uiOk ("version=" + $uiRemote.version + " local=" + $uiLocalVersion + " app_sha=" + $uiRemote.files.'app.js'.sha256)

  $staticRoot = Join-Path $PSScriptRoot "..\app\static"
  $indexText = Get-Content (Join-Path $staticRoot "index.html") -Raw -Encoding UTF8
  $appText = Get-Content (Join-Path $staticRoot "app.js") -Raw -Encoding UTF8
  $mathOk = $indexText.Contains("['\\(', '\\)']") -and $indexText.Contains("['\\[', '\\]']") -and
    $appText.Contains("\\\[([\s\S]+?)\\\]") -and $appText.Contains("\\\(([\s\S]+?)\\\)")
  Add-Result "公式渲染四分隔符" $mathOk ("MathJax 配置与引用包装")

  $siteHealth = Web-Request "$base/api/health"
  Add-Result "网站 /api/health" ($siteHealth.StatusCode -eq 200) ("status=" + $siteHealth.StatusCode)

  $accountHealth = Web-Request "$base/account-api/health"
  Add-Result "账号服务 /account-api/health" ($accountHealth.StatusCode -eq 200) ("status=" + $accountHealth.StatusCode)
  $hostSetup = Curl-Result $expectedSetupUrl -Head
  Add-Result "主机 Setup 资产" ($hostSetup.Code -eq "200") ("HTTP " + $hostSetup.Code)
  if (-not $SkipPayload) {
    $hostPayload = Curl-Result "$base/downloads/$payloadAsset" -Head
    Add-Result "主机安装器载荷" ($hostPayload.Code -eq "200") ("HTTP " + $hostPayload.Code)
  }

  if (-not $SkipGitHub) {
    $gh = Curl-Result $repoAsset -Follow -Head
    Add-Result "GitHub Setup 资产" ($gh.Code -eq "200") ("HTTP " + $gh.Code)
    $ghZip = Curl-Result $repoZipAsset -Follow -Head
    Add-Result "GitHub ZIP 资产" ($ghZip.Code -eq "200") ("HTTP " + $ghZip.Code)
    if (-not $SkipPayload) {
      $ghPayload = Curl-Result $repoPayloadAsset -Follow -Head
      Add-Result "GitHub 安装器载荷" ($ghPayload.Code -eq "200") ("HTTP " + $ghPayload.Code)
    }
  }

  if ($ZipPath) {
    if (-not (Test-Path -LiteralPath $ZipPath)) {
      Add-Result "本地 ZIP" $false ("文件不存在: " + $ZipPath)
    } else {
      $file = Get-Item -LiteralPath $ZipPath
      $hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash
      $hashOk = $true
      if ($ExpectedSha256) {
        $hashOk = ($hash -ieq $ExpectedSha256.Trim())
      }
      Add-Result "本地 ZIP" $hashOk ("size=" + $file.Length + " sha256=" + $hash)
    }
  }
} catch {
  Add-Result "执行异常" $false $_.Exception.Message
}

$failed = @($results | Where-Object { -not $_.Pass })
Write-Host ""
Write-Host ("检查完成: {0} 项，通过 {1}，失败 {2}" -f $results.Count, ($results.Count - $failed.Count), $failed.Count)
if ($failed.Count -gt 0) { exit 1 }
