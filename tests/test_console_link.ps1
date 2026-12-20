# 高数 AI · 管理工具（在线管理.ps1）客户端合成单测
# Windows PowerShell 5.1；仅使用本机回环随机端口合成 HTTP 服务与合成数据，不连接真实服务、不读取真实配置。
# 仅写临时合成绑定，不显示可见窗口、不打印令牌/密码；测试结束清理全部资源。

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$script:AssertCount = 0
$script:Failures = New-Object System.Collections.ArrayList
$script:ActiveUi = $null
$script:ScenarioHandler = $null
$script:Server = $null
$script:Code = 'abcdef0123456789' * 4
$script:CodeUpper = $script:Code.ToUpperInvariant()
$script:OtherCode = 'fedcba9876543210' * 4
$script:FakeToken = 'synthetic-token-ABCDEF123456'
$script:InfoOkBody = '{"service":"gaoshu-ai-study","version":1}'
$script:CheckOkBody = '{"service":"gaoshu-ai-study","version":1,"fingerprint":"' + $script:Code + '"}'

function Assert-True {
    param([bool]$Condition, [string]$Message)
    $script:AssertCount++
    if (-not $Condition) { [void]$script:Failures.Add($Message) }
}

function Assert-Equal {
    param($Actual, $Expected, [string]$Message)
    $script:AssertCount++
    $same = $false
    if ($null -eq $Actual -or $null -eq $Expected) { $same = ($null -eq $Actual -and $null -eq $Expected) }
    elseif ($Actual -is [string] -or $Expected -is [string]) { $same = [string]::Equals([string]$Actual, [string]$Expected, [StringComparison]::Ordinal) }
    elseif ($Actual -is [bool] -or $Expected -is [bool]) { $same = ([bool]$Actual -eq [bool]$Expected) }
    else { $same = ($Actual -eq $Expected) }
    if (-not $same) { [void]$script:Failures.Add($Message) }
}

function Assert-Match {
    param([string]$Text, [string]$Pattern, [string]$Message)
    $script:AssertCount++
    if ($null -eq $Text -or -not [regex]::IsMatch($Text, $Pattern)) { [void]$script:Failures.Add($Message) }
}

function New-JsonResponse {
    param([int]$Status = 200, [string]$Body = '{}', [hashtable]$Headers = $null)
    $h = @{}
    if ($null -ne $Headers) { foreach ($k in $Headers.Keys) { $h[$k] = $Headers[$k] } }
    return @{ Status = $Status; Headers = $h; Body = $Body }
}

function Start-SyntheticServer {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
    return @{
        Listener = $listener
        Origin = ('http://127.0.0.1:' + $port)
        RequestLog = [System.Collections.ArrayList]::new()
    }
}

function Read-SyntheticHttpRequest {
    param([System.Net.Sockets.TcpClient]$Client)
    $crlf = [string]::Concat([char]13, [char]10)
    $sep = $crlf + $crlf
    $stream = $Client.GetStream()
    $stream.ReadTimeout = 3000
    $stream.WriteTimeout = 3000
    $ms = [System.IO.MemoryStream]::new()
    $buffer = New-Object byte[] 4096
    $text = ''
    $headerEnd = -1
    while ($headerEnd -lt 0) {
        $n = $stream.Read($buffer, 0, $buffer.Length)
        if ($n -le 0) { break }
        $ms.Write($buffer, 0, $n)
        $text = [System.Text.Encoding]::ASCII.GetString($ms.ToArray())
        $headerEnd = $text.IndexOf($sep)
    }
    $headerText = if ($headerEnd -ge 0) { $text.Substring(0, $headerEnd) } else { $text }
    $lines = $headerText -split [regex]::Escape($crlf)
    $requestLine = if ($lines.Count -gt 0) { [string]$lines[0] } else { '' }
    $parts = $requestLine -split ' '
    $method = if ($parts.Count -gt 0) { $parts[0] } else { '' }
    $target = if ($parts.Count -gt 1) { $parts[1] } else { '' }
    $path = ($target -split [regex]::Escape('?'))[0]
    $headers = @{}
    for ($i = 1; $i -lt $lines.Count; $i++) {
        $line = [string]$lines[$i]
        $colon = $line.IndexOf(':')
        if ($colon -gt 0) {
            $name = $line.Substring(0, $colon).Trim()
            $value = $line.Substring($colon + 1).Trim()
            if ($headers.ContainsKey($name)) { $headers[$name] = [string]$headers[$name] + ', ' + $value }
            else { $headers[$name] = $value }
        }
    }
    $contentLength = 0
    if ($headers.ContainsKey('Content-Length')) { $contentLength = [int]$headers['Content-Length'] }
    $bodyStart = if ($headerEnd -ge 0) { $headerEnd + $sep.Length } else { $ms.Length }
    $raw = $ms.ToArray()
    while (($raw.Length - $bodyStart) -lt $contentLength) {
        $n = $stream.Read($buffer, 0, $buffer.Length)
        if ($n -le 0) { break }
        $ms.Write($buffer, 0, $n)
        $raw = $ms.ToArray()
    }
    $availableBody = [Math]::Max(0, $raw.Length - $bodyStart)
    $bodyLength = [Math]::Min($contentLength, $availableBody)
    $body = if ($bodyLength -gt 0) { [System.Text.Encoding]::UTF8.GetString($raw, $bodyStart, $bodyLength) } else { '' }
    return @{ Method = $method; Target = $target; Path = $path; HeaderText = $headerText; Headers = $headers; Body = $body }
}

function Send-SyntheticHttpResponse {
    param([System.Net.Sockets.TcpClient]$Client, [hashtable]$Response)
    $crlf = [string]::Concat([char]13, [char]10)
    $status = [int]$Response.Status
    $reason = switch ($status) {
        200 { 'OK' }
        302 { 'Found' }
        401 { 'Unauthorized' }
        403 { 'Forbidden' }
        404 { 'Not Found' }
        409 { 'Conflict' }
        422 { 'Unprocessable Entity' }
        500 { 'Internal Server Error' }
        503 { 'Service Unavailable' }
        default { 'OK' }
    }
    $body = if ($Response.ContainsKey('Body') -and $null -ne $Response.Body) { [string]$Response.Body } else { '' }
    $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($body)
    $headers = @{}
    if ($Response.ContainsKey('Headers') -and $null -ne $Response.Headers) { foreach ($k in $Response.Headers.Keys) { $headers[$k] = [string]$Response.Headers[$k] } }
    if (-not $headers.ContainsKey('Content-Type')) { $headers['Content-Type'] = 'application/json; charset=utf-8' }
    if (-not $headers.ContainsKey('Content-Length')) { $headers['Content-Length'] = [string]$bodyBytes.Length }
    if (-not $headers.ContainsKey('Connection')) { $headers['Connection'] = 'close' }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append((('HTTP/1.1 {0} {1}' -f $status, $reason) + $crlf))
    foreach ($k in $headers.Keys) { [void]$sb.Append((([string]$k + ': ' + [string]$headers[$k]) + $crlf)) }
    [void]$sb.Append($crlf)
    $headBytes = [System.Text.Encoding]::ASCII.GetBytes($sb.ToString())
    $stream = $Client.GetStream()
    $stream.Write($headBytes, 0, $headBytes.Length)
    if ($bodyBytes.Length -gt 0) { $stream.Write($bodyBytes, 0, $bodyBytes.Length) }
    $stream.Flush()
}

function Invoke-ServerPump {
    param($Server, [scriptblock]$Handler, [scriptblock]$Done, [int]$TimeoutMs = 6000)
    $deadline = [DateTime]::UtcNow.AddMilliseconds($TimeoutMs)
    while (-not (& $Done)) {
        if ([DateTime]::UtcNow -ge $deadline) { return $false }
        [System.Windows.Forms.Application]::DoEvents()
        if ($Server.Listener.Pending()) {
            $client = $Server.Listener.AcceptTcpClient()
            try {
                $req = Read-SyntheticHttpRequest -Client $client
                Assert-True (-not $req.Headers.ContainsKey('X-Gaoshu-Instance')) '任何请求都不应携带旧实例头'
                $resp = & $Handler $req
                Send-SyntheticHttpResponse -Client $client -Response $resp
                [void]$Server.RequestLog.Add($req)
            } finally {
                try { $client.Close() } catch { }
            }
        } else {
            Start-Sleep -Milliseconds 5
        }
    }
    [System.Windows.Forms.Application]::DoEvents()
    return $true
}

function New-SyntheticSession {
    param([string]$Fingerprint = $script:Code)
    return New-ConsoleSession -Origin $script:Server.Origin -Token $script:FakeToken -Username 'admin_demo' -ExpiresAt ([DateTimeOffset]::UtcNow.AddMinutes(20)) -Fingerprint $Fingerprint
}

function New-PreparedVerifiedLoginUi {
    $ui = New-ConsoleLoginWindow -InitialAddress $script:Server.Origin
    $ui.Controls.AddressBox.Text = $script:Server.Origin
    $ui.State.Verified = $true
    $ui.State.Origin = $script:Server.Origin
    $ui.State.Address = $script:Server.Origin
    $ui.State.Instance = $script:Code
    Update-ConsoleLoginUi -Ui $ui
    $ui.Controls.UsernameBox.Text = 'admin_demo'
    $ui.Controls.PasswordBox.Text = 'SyntheticPass_123!'
    return $ui
}

function Invoke-LoginCheckScenario {
    param([string]$Name, [scriptblock]$Handler, [int]$ExpectedRequests, [string]$StatusPattern, [string]$BadgePattern)
    $ui = New-ConsoleLoginWindow -InitialAddress $script:Server.Origin
    $script:ActiveUi = $ui
    $script:Server.RequestLog.Clear()
    Invoke-ConsoleLoginTestConnection -Ui $ui
    $done = Invoke-ServerPump -Server $script:Server -Handler $Handler -Done { ($script:ActiveUi.State.Busy -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done ($Name + '：请求应在超时前结束')
    Assert-True (-not $ui.State.Verified) ($Name + '：不得通过核验')
    Assert-True (-not $ui.State.Authenticated) ($Name + '：不得自动登录')
    Assert-True (-not $ui.Controls.UsernameBox.Enabled) ($Name + '：用户名输入应保持禁用')
    Assert-True (-not $ui.Controls.PasswordBox.Enabled) ($Name + '：密码输入应保持禁用')
    Assert-True (-not $ui.Controls.AddressBox.ReadOnly) ($Name + '：验证失败后地址应可修改')
    Assert-Equal $ExpectedRequests $script:Server.RequestLog.Count ($Name + '：请求次数应正确')
    Assert-Match $ui.Controls.StatusLabel.Text $StatusPattern ($Name + '：状态提示应区分错误类型')
    if ($BadgePattern) { Assert-Match $ui.Controls.VerifyBadge.Text $BadgePattern ($Name + '：徽标应区分错误类型') }
    $ui.Form.Dispose()
}

function Invoke-DashboardMoment {
    param($Dash, [scriptblock]$Handler, [scriptblock]$Done, [string]$Name)
    $script:ActiveUi = $Dash
    $finished = Invoke-ServerPump -Server $script:Server -Handler $Handler -Done $Done -TimeoutMs 6000
    Assert-True $finished ($Name + '：刷新应在超时前结束')
}

function Open-OffscreenDashboard {
    param([string]$Fingerprint = $script:Code)
    $session = New-SyntheticSession -Fingerprint $Fingerprint
    $script:UsersStatus = 200
    $script:UsersEcho = 'ok'
    $script:UsersBodyMode = 'admins'
    $dash = New-ConsoleDashboardWindow -Session $session
    $form = $dash.Form
    $form.WindowState = [System.Windows.Forms.FormWindowState]::Normal
    $form.Size = [System.Drawing.Size]::new(1320, 820)
    $form.ShowInTaskbar = $false
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $form.Location = [System.Drawing.Point]::new(-32000, -32000)
    $form.Opacity = 0
    $script:ActiveUi = $dash
    $form.Show()
    [System.Windows.Forms.Application]::DoEvents()
    $initialDone = Invoke-ServerPump -Server $script:Server -Handler $script:UsersHandler -Done { [bool]$script:ActiveUi.State.Initialized -and ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    return @{ Dash = $dash; Session = $session; Done = $initialDone }
}

function Close-OffscreenDashboard {
    param($Dash)
    try {
        $Dash.State.AllowClose = $true
        $Dash.Form.Hide()
        $Dash.Form.Close()
        $Dash.Form.Dispose()
    } catch { }
}

function Test-ControlTextsExclude {
    param($Form, [string]$Forbidden, [string]$Message)
    $stack = New-Object System.Collections.Stack
    foreach ($ctrl in $Form.Controls) { $stack.Push($ctrl) }
    $found = $false
    while ($stack.Count -gt 0) {
        $ctrl = $stack.Pop()
        if ($null -ne $ctrl.Text -and ([string]$ctrl.Text).Contains($Forbidden)) { $found = $true }
        foreach ($child in $ctrl.Controls) { $stack.Push($child) }
    }
    Assert-True (-not $found) $Message
}

# ---------- 0. 文件编码、解析与安全常量 ----------
$root = Split-Path -Parent $PSScriptRoot
$consolePath = Join-Path $root 'admin-console\在线管理.ps1'
$bytes = [System.IO.File]::ReadAllBytes($consolePath)
Assert-True ($bytes.Length -gt 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) '在线管理.ps1 必须保留 UTF-8 BOM'
$sourceText = [System.IO.File]::ReadAllText($consolePath, [System.Text.Encoding]::UTF8)
Assert-True (-not $sourceText.Contains('8002')) '在线管理.ps1 不得再含默认 8002'
Assert-Match $sourceText "ConsoleDefaultAddress = ''" '默认地址应为空，不预置任何端口'
$parseErrors = $null
$parseTokens = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($consolePath, [ref]$parseTokens, [ref]$parseErrors)
Assert-Equal 0 $parseErrors.Count '在线管理.ps1 应能被 Windows PowerShell 5.1 正确解析'
. $consolePath
$tempName = 'gaoshu-console-' + [Guid]::NewGuid().ToString('N')
$testRoot = [IO.Path]::GetFullPath([IO.Path]::Combine([IO.Path]::GetTempPath(), $tempName))
$script:ConsolePinDirectory = [IO.Path]::Combine($testRoot, 'instances')
$script:Consent = $false
$script:PromptCount = 0
function Confirm-ConsoleInstanceChange {
    param($Ui)
    $script:PromptCount++
    Assert-True (-not $Ui.State.Verified -and -not $Ui.Controls.UsernameBox.Enabled -and -not $Ui.Controls.PasswordBox.Enabled) '询问切换时不得开放凭据输入'
    return $script:Consent
}
Assert-True ($null -ne (Get-Command New-ConsoleLoginWindow -ErrorAction SilentlyContinue)) '主脚本应可 dot-source'
Assert-Match $sourceText '本体免费' '源码应体现本体免费'
Assert-Match $sourceText '独立访客' '帮助应说明分享满 3 位独立访客规则'
Assert-True (-not $sourceText.Contains('待完成门槛')) '不应残留旧门槛汇总文案'
Assert-Equal '本体免费' (Get-ConsoleKindLabel -Kind 'forever') 'forever 新学生应显示为本体免费'
Assert-Match (Get-ConsoleKindLabel -Kind 'trial') '历史' '旧套餐值应体现为历史'
Assert-Match (Get-ConsoleKindLabel -Kind 'paid') '历史' '旧付费值应体现为历史'
Assert-Match (Get-ConsoleKindLabel -Kind 'test') '历史' '测试服旧值应体现为历史'
Assert-Match (Get-ConsoleKindLabel -Kind 'free') '历史' '旧未开通值应体现为历史'
Assert-Equal '可使用' (Get-ConsoleAccessLabel -Access 'ready') 'ready 应显示为可使用'
Assert-Equal '待问卷' (Get-ConsoleAccessLabel -Access 'pending') 'pending 应显示为待问卷'
Assert-Match (Get-ConsoleAccessLabel -Access 'expired') '历史' 'expired 旧枚举应显示为历史'
Assert-Equal '已停用' (Get-ConsoleAccessLabel -Access 'inactive') 'inactive 应显示为已停用'
Assert-Equal $script:ConsoleKindValues.Count $script:ConsoleKindLabels.Count '类型筛选值与标签数量应一致'
Assert-Equal $script:ConsoleAccessValues.Count $script:ConsoleAccessLabels.Count '访问筛选值与标签数量应一致'
Assert-Equal 5 $script:ConsoleAccessValues.Count '旧访问枚举兼容值应保留'
Assert-Equal 4 $script:ConsoleAccessFilterValues.Count '界面状态筛选应只保留四项'
Assert-Equal '全部,可使用,待问卷,已停用' ($script:ConsoleAccessFilterLabels -join ',') '界面状态筛选文案应正确'
Assert-Match (Get-ConsoleUsersPathAndQuery -Page 1 -PageSize 50 -Access 'expired') 'access=expired' '旧枚举 access 参数仍应兼容'
Assert-Match (Get-ConsoleUsersPathAndQuery -Page 1 -PageSize 50 -Access 'pending') 'access=pending' '新待问卷筛选参数应正确'
Assert-Equal '免做' (Get-ConsoleProgressText -Item @{ kind = 'admin'; gate_required = $false; survey_done = $false; share_visits = 0; share_required = 3 }) '管理员进度应显示免做'
Assert-Match (Get-ConsoleProgressText -Item @{ kind = 'forever'; gate_required = $false; survey_done = $false; share_visits = 1; share_required = 3 }) '免做' '历史普通账号应显示免做'
$newProgress = Get-ConsoleProgressText -Item @{ kind = 'forever'; gate_required = $true; survey_done = $false; share_visits = 3; share_required = 3 }
Assert-Match $newProgress '问卷未完成' '新账号应显示问卷进度'
Assert-Match $newProgress '转发 3/3' '新账号应显示转发进度'
Assert-True (-not $newProgress.Contains('门槛关闭')) '新账号进度不应再显示门槛关闭'

# ---------- 1. 纯函数：实例指纹、严格 JSON、回显头、状态与错误分类 ----------
Assert-True (Test-ConsoleFingerprint $script:Code) '64 位小写指纹有效'
foreach ($invalid in @('', $script:CodeUpper, $script:Code.Substring(1), ($script:Code + "`n"), ('g' * 64), 123)) {
    Assert-True (-not (Test-ConsoleFingerprint $invalid)) '指纹必须严格匹配 64 位小写十六进制'
}
Assert-Equal 'https://example.test' (Test-ConsoleServerAddress 'HTTPS://EXAMPLE.TEST:443/').Origin 'HTTPS 默认端口归一化'
Assert-Equal 'http://localhost' (Test-ConsoleServerAddress 'http://localhost:80').Origin 'HTTP 默认端口归一化'
Assert-Equal (Get-ConsolePinPath 'https://example.test') (Get-ConsolePinPath 'HTTPS://EXAMPLE.TEST:443/') '同地址应共用记录'
Assert-Match $sourceText 'MessageBoxDefaultButton\]::Button2' '切换对话框必须默认否'

Assert-True (Test-ConsoleInstanceEcho -EchoValues @($script:Code) -ExpectedInstance $script:Code) '回显头恰好一个且相等应通过'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues $null -ExpectedInstance $script:Code)) '缺少回显头应拒绝'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues @() -ExpectedInstance $script:Code)) '空回显头应拒绝'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues @($script:OtherCode) -ExpectedInstance $script:Code)) '不相等回显头应拒绝'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues @($script:CodeUpper) -ExpectedInstance $script:Code)) '大写回显头应拒绝'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues @($script:Code, $script:Code) -ExpectedInstance $script:Code)) '多个回显头应拒绝'
Assert-True (-not (Test-ConsoleInstanceEcho -EchoValues @($script:Code + ', ' + $script:Code) -ExpectedInstance $script:Code)) '合并回显头应拒绝'

$addr = Test-ConsoleServerAddress -Address 'http://127.0.0.1:18000/'
Assert-True ($addr.Ok -and $addr.Origin -eq 'http://127.0.0.1:18000') '回环 127.0.0.1 http 应允许并规范化'
Assert-True (Test-ConsoleServerAddress -Address 'http://localhost:18000').Ok 'localhost http 回环应允许'
Assert-True (Test-ConsoleServerAddress -Address 'http://[::1]:18000').Ok 'IPv6 回环 http 应允许'
Assert-True (-not (Test-ConsoleServerAddress -Address 'http://127.0.0.2:18000').Ok) '非允许回环地址 http 应拒绝'
Assert-True (-not (Test-ConsoleServerAddress -Address 'http://example.com').Ok) '非回环 http 应拒绝'
Assert-True (Test-ConsoleServerAddress -Address 'https://example.com').Ok '非回环 https 应允许'
Assert-True (-not (Test-ConsoleServerAddress -Address 'https://example.com/path').Ok) '带路径地址应拒绝'
Assert-True (-not (Test-ConsoleServerAddress -Address 'https://example.com?q=1').Ok) '带查询地址应拒绝'
Assert-True (-not (Test-ConsoleServerAddress -Address 'https://user@example.com').Ok) '带用户信息地址应拒绝'

$infoOk = ConvertFrom-ConsoleJsonText -Text $script:InfoOkBody
Assert-True (Test-ConsoleDirectoryInfo -Object $infoOk) '严格 V1 info JSON 应通过'
$vWrongService = Get-ConsoleDirectoryInfoVerdict -Object (ConvertFrom-ConsoleJsonText -Text '{"service":"other-service","version":1}')
Assert-True (-not $vWrongService.Ok -and $vWrongService.Code -eq 'wrong_service') '错服务应识别为 wrong_service'
$vWrongVersion = Get-ConsoleDirectoryInfoVerdict -Object (ConvertFrom-ConsoleJsonText -Text '{"service":"gaoshu-ai-study","version":2}')
Assert-True (-not $vWrongVersion.Ok -and $vWrongVersion.Code -eq 'wrong_version') '错版本应识别为 wrong_version'
$vBoolVersion = Get-ConsoleDirectoryInfoVerdict -Object (ConvertFrom-ConsoleJsonText -Text '{"service":"gaoshu-ai-study","version":true}')
Assert-True (-not $vBoolVersion.Ok -and $vBoolVersion.Code -eq 'wrong_version') '布尔版本应拒绝'
$vExtra = Get-ConsoleDirectoryInfoVerdict -Object (ConvertFrom-ConsoleJsonText -Text '{"service":"gaoshu-ai-study","version":1,"extra":true}')
Assert-True (-not $vExtra.Ok -and $vExtra.Code -eq 'wrong_shape') 'V1 额外字段应拒绝'
$vArray = Get-ConsoleDirectoryInfoVerdict -Object (ConvertFrom-ConsoleJsonText -Text '[]')
Assert-True (-not $vArray.Ok) '非对象 info 响应应拒绝'

$checkOk = ConvertFrom-ConsoleInstanceCheckPayload -Object (ConvertFrom-ConsoleJsonText -Text $script:CheckOkBody)
Assert-True ($checkOk.Ok -and $checkOk.Fingerprint -ceq $script:Code) '严格 identity 响应应通过'
foreach ($bad in @($script:CheckOkBody.Replace('version":1','version":2'), $script:CheckOkBody.Replace('gaoshu-ai-study','other-service'), $script:CheckOkBody.Replace('fingerprint','instance_id'), $script:CheckOkBody.Replace($script:Code,$script:CodeUpper))) {
    Assert-True (-not (ConvertFrom-ConsoleInstanceCheckPayload -Object (ConvertFrom-ConsoleJsonText $bad)).Ok) 'identity 不接受旧格式、错误服务、版本或大写指纹'
}

$msg404Info = Get-ConsoleHttpStatusMessage -StatusCode 404 -Kind 'Info'
$msg404Check = Get-ConsoleHttpStatusMessage -StatusCode 404 -Kind 'Check'
$msg409Check = Get-ConsoleHttpStatusMessage -StatusCode 409 -Kind 'Check'
$msg409Login = Get-ConsoleHttpStatusMessage -StatusCode 409 -Kind 'Login'
$msg409Users = Get-ConsoleHttpStatusMessage -StatusCode 409 -Kind 'Users'
$msg503Check = Get-ConsoleHttpStatusMessage -StatusCode 503 -Kind 'Check'
$msg401Login = Get-ConsoleHttpStatusMessage -StatusCode 401 -Kind 'Login'
$msg302Info = Get-ConsoleHttpStatusMessage -StatusCode 302 -Kind 'Info'
Assert-Match $msg404Info '404' 'info 404 提示应含 HTTP 404'
Assert-Match $msg404Check '404' 'check 404 提示应含 HTTP 404'
Assert-Match $msg409Check '409' 'check 409 提示应含 HTTP 409'
Assert-Match $msg409Login '409' 'login 409 提示应含 HTTP 409'
Assert-Match $msg409Users '409' 'users 409 提示应含 HTTP 409'
Assert-Match $msg503Check '503' 'check 503 提示应含 HTTP 503'
Assert-Match $msg401Login '账号不可用' 'login 401 应明确账号不可用'
Assert-Match $msg302Info '重定向' '3xx 应明确重定向'
Assert-True ($msg409Check -ne $msg503Check -and $msg404Check -ne $msg409Check -and $msg401Login -ne $msg409Login) '各类 HTTP 错误提示应互不相同'

$errCancel = ConvertTo-ConsoleExchangeError -Exception ([System.OperationCanceledException]::new('x')) -Operation @{ Kind = 'Check' }
$errTls = ConvertTo-ConsoleExchangeError -Exception ([System.Security.Authentication.AuthenticationException]::new('x')) -Operation @{ Kind = 'Check' }
$errIo = ConvertTo-ConsoleExchangeError -Exception ([System.IO.IOException]::new('x')) -Operation @{ Kind = 'Info' }
$errNet = ConvertTo-ConsoleExchangeError -Exception ([System.Exception]::new('x')) -Operation @{ Kind = 'Info' }
Assert-True ($errCancel.ErrorCode -eq 'timeout' -and $errCancel.Message -match '超时') '超时应识别为 timeout'
Assert-True ($errTls.ErrorCode -eq 'tls' -and $errTls.Message -match 'TLS') 'TLS 错误应识别为 tls'
Assert-True ($errIo.ErrorCode -eq 'network' -and $errIo.Message -match '网络') 'IO 异常应识别为网络错误'
Assert-True ($errNet.ErrorCode -eq 'network' -and $errNet.Message -match '网络') '未知连接异常应识别为网络错误'

# ---------- 2. 会话键与清理 ----------
$sessPure = New-ConsoleSession -Origin 'http://127.0.0.1:18000' -Token $script:FakeToken -Username 'admin_demo' -ExpiresAt ([DateTimeOffset]::UtcNow.AddMinutes(5)) -Fingerprint $script:Code
Assert-Equal $script:Code $sessPure.Instance '会话应保存 64 位小写 Instance 键'
Assert-Equal $script:FakeToken $sessPure.Token '会话令牌应保留在内存会话中'
Clear-ConsoleSession -Session $sessPure
Assert-True ($null -eq $sessPure.Token -and $null -eq $sessPure.Origin -and $null -eq $sessPure.Instance -and $null -eq $sessPure.Username) 'Clear-ConsoleSession 应清除令牌、地址、实例与用户名'

# ---------- 3. 合成 HTTP 服务与完整测试连接/登录/刷新 ----------
$script:Server = Start-SyntheticServer
try {
    # 3.1 输入校验不产生网络请求
    $server = $script:Server
    $server.RequestLog.Clear()
    $ui = New-ConsoleLoginWindow -InitialAddress 'http://example.com'
    Invoke-ConsoleLoginTestConnection -Ui $ui
    Assert-Equal 0 $server.RequestLog.Count '非回环 http 不得发起网络请求'
    Assert-Match $ui.Controls.VerifyBadge.Text '地址' '非法地址应提示地址错误'
    $ui.Form.Dispose()

    # 3.2 首次核验不写入
    $ui = New-ConsoleLoginWindow -InitialAddress $server.Origin
    $script:ActiveUi = $ui
    $server.RequestLog.Clear()
    $script:ScenarioHandler = {
        param($req)
        if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Status 200 -Body $script:InfoOkBody }
        if ($req.Path -eq '/api/study-link/v1/identity') { return New-JsonResponse -Status 200 -Body $script:CheckOkBody }
        return New-JsonResponse -Status 404 -Body '{}'
    }
    Invoke-ConsoleLoginTestConnection -Ui $ui
    $done = Invoke-ServerPump -Server $server -Handler $script:ScenarioHandler -Done { ($script:ActiveUi.State.Busy -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '测试连接两次核验应完成'
    Assert-True $ui.State.Verified '两次核验成功后才应 Verified'
    Assert-Equal $script:Code $ui.State.Instance '内存应有指纹'
    Assert-Equal 0 $script:PromptCount '首次连接不应询问'
    Assert-True (-not [IO.Directory]::Exists($testRoot)) '测试连接不应创建绑定目录'
    Test-ControlTextsExclude $ui.Form $script:Code '登录表单不得显示指纹'
    Assert-True $ui.Controls.AddressBox.ReadOnly '验证后地址应锁定'
    Assert-True $ui.Controls.UsernameBox.Enabled '验证后用户名输入应启用'
    Assert-True $ui.Controls.PasswordBox.Enabled '验证后密码输入应启用'
    Assert-True (-not $ui.Controls.LoginButton.Enabled) '凭据为空时登录按钮应禁用'
    Assert-Equal 2 $server.RequestLog.Count '测试连接应恰好发出两次请求'
    $infoReq = $server.RequestLog[0]
    $checkReq = $server.RequestLog[1]
    Assert-True ($infoReq.Method -eq 'GET' -and $infoReq.Path -eq '/api/admin-directory/info') '第一次应为 GET info'
    Assert-True (-not $infoReq.Headers.ContainsKey('X-Gaoshu-Instance-Fingerprint')) 'info 请求不得带实例头'
    Assert-True (-not $infoReq.Headers.ContainsKey('Authorization')) 'info 请求不得带令牌'
    Assert-True ($checkReq.Method -eq 'GET' -and $checkReq.Path -eq '/api/study-link/v1/identity') '第二次应为 GET check'
    foreach ($anonymous in @($infoReq, $checkReq)) {
        Assert-True (-not $anonymous.Headers.ContainsKey('X-Gaoshu-Instance-Fingerprint') -and -not $anonymous.Headers.ContainsKey('Authorization') -and -not $anonymous.Headers.ContainsKey('Cookie') -and -not $anonymous.Body) '匿名请求不得带身份或凭据'
    }
    Assert-Match $ui.Controls.VerifyBadge.Text '已核验' '核验成功徽标应显示已核验'
    Assert-Match $ui.Controls.StatusLabel.Text '已核验' '核验成功状态应提示可登录'

    # 3.3 登录成功：请求带实例头，响应复核回显头
    $ui.Controls.UsernameBox.Text = 'admin_demo'
    $ui.Controls.PasswordBox.Text = 'SyntheticPass_123!'
    Assert-True $ui.Controls.LoginButton.Enabled '用户名和密码填写后登录按钮应启用'
    $server.RequestLog.Clear()
    $script:ScenarioHandler = {
        param($req)
        if ($req.Method -eq 'POST' -and $req.Path -eq '/api/admin-directory/login') {
            return New-JsonResponse -Status 200 -Body ('{"token":"' + $script:FakeToken + '","expires_at":"2099-01-01T00:00:00+00:00","username":"admin_demo","version":1}') -Headers @{ 'X-Gaoshu-Instance-Fingerprint' = $script:Code }
        }
        return New-JsonResponse -Status 404 -Body '{}'
    }
    $script:ActiveUi = $ui
    Invoke-ConsoleLoginSubmit -Ui $ui
    $done = Invoke-ServerPump -Server $server -Handler $script:ScenarioHandler -Done { ($script:ActiveUi.State.Busy -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '登录请求应完成'
    Assert-True $ui.State.Authenticated '回显头一致时登录应成功'
    Assert-True ($null -ne $ui.State.Session) '登录成功应产生内存会话'
    Assert-Equal $script:Code $ui.State.Session.Instance '会话应记录已核验实例指纹'
    Assert-Equal 'admin_demo' $ui.State.Session.Username '会话用户名应匹配'
    Assert-Equal '' $ui.Controls.PasswordBox.Text '登录成功后应清空密码框'
    Assert-Equal 1 $server.RequestLog.Count '登录应只发一次请求'
    $loginReq = $server.RequestLog[0]
    Assert-Equal $script:Code $loginReq.Headers['X-Gaoshu-Instance-Fingerprint'] '登录请求应带实例头'
    Assert-True (-not $loginReq.Headers.ContainsKey('Authorization')) '登录请求不得带令牌'
    $loginBody = $loginReq.Body | ConvertFrom-Json
    Assert-Equal 'admin_demo' $loginBody.username '登录请求体应含用户名'
    Assert-Equal 'SyntheticPass_123!' $loginBody.password '登录请求体应含密码'
    Assert-True (-not $ui.Controls.StatusLabel.Text.Contains($script:FakeToken)) '界面状态不得显示令牌'
    Assert-True (-not $ui.Controls.VerifyBadge.Text.Contains($script:FakeToken)) '界面徽标不得显示令牌'
    Test-ControlTextsExclude -Form $ui.Form -Forbidden $script:FakeToken -Message '登录窗口任何控件文本不得出现令牌'
    $pinPath = Get-ConsolePinPath $server.Origin
    Assert-Match ([IO.Path]::GetFileName($pinPath)) '^[a-f0-9]{64}\.pin$' '记录名仅为地址摘要'
    Assert-Equal $script:Code ([IO.File]::ReadAllText($pinPath)) '登录成功才写入指纹，不能写入凭据或地址'
    Assert-Equal 64 ([IO.FileInfo]::new($pinPath)).Length '只写 64 字节'
    $loginHandler = $script:ScenarioHandler
    $ui.State.Session = $null
    $ui.State.Authenticated = $false
    $ui.Form.Dispose()

    # 3.4 测试连接失败分类（错服务、错版本、404/409/503、重定向、严格 JSON）
    Invoke-LoginCheckScenario -Name '错服务' -Handler {
        param($req)
        return New-JsonResponse -Status 200 -Body '{"service":"other-service","version":1}'
    } -ExpectedRequests 1 -StatusPattern '不是高数 AI 学习服务' -BadgePattern '不是高数 AI 学习服务'
    Invoke-LoginCheckScenario -Name '错版本' -Handler {
        param($req)
        return New-JsonResponse -Status 200 -Body '{"service":"gaoshu-ai-study","version":2}'
    } -ExpectedRequests 1 -StatusPattern '版本不兼容' -BadgePattern '版本不兼容'
    Invoke-LoginCheckScenario -Name 'info 非严格 JSON' -Handler {
        param($req)
        return New-JsonResponse -Status 200 -Body '{"service":"gaoshu-ai-study","version":1,"extra":true}'
    } -ExpectedRequests 1 -StatusPattern '严格|格式' -BadgePattern '服务身份响应异常'
    Invoke-LoginCheckScenario -Name 'info 404' -Handler {
        param($req)
        return New-JsonResponse -Status 404 -Body '{}'
    } -ExpectedRequests 1 -StatusPattern 'HTTP 404' -BadgePattern '接口不存在'
    Invoke-LoginCheckScenario -Name 'info 302 重定向不跟随' -Handler {
        param($req)
        return New-JsonResponse -Status 302 -Body '' -Headers @{ 'Location' = 'http://127.0.0.1:1/redirected' }
    } -ExpectedRequests 1 -StatusPattern '重定向' -BadgePattern '重定向'
    Invoke-LoginCheckScenario -Name 'check 409' -Handler {
        param($req)
        if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Status 200 -Body $script:InfoOkBody }
        return New-JsonResponse -Status 409 -Body '{"detail":{"code":"instance_mismatch"}}'
    } -ExpectedRequests 2 -StatusPattern 'HTTP 409' -BadgePattern '实例不匹配'
    Invoke-LoginCheckScenario -Name 'check 503' -Handler {
        param($req)
        if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Status 200 -Body $script:InfoOkBody }
        return New-JsonResponse -Status 503 -Body '{}'
    } -ExpectedRequests 2 -StatusPattern 'HTTP 503' -BadgePattern '实例校验暂不可用'
    Invoke-LoginCheckScenario -Name 'check 404' -Handler {
        param($req)
        if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Status 200 -Body $script:InfoOkBody }
        return New-JsonResponse -Status 404 -Body '{}'
    } -ExpectedRequests 2 -StatusPattern 'HTTP 404' -BadgePattern '不支持实例核验'
    foreach ($badBody in @($script:CheckOkBody.Replace($script:Code,$script:CodeUpper), $script:CheckOkBody.Replace('fingerprint','instance_id'), $script:CheckOkBody.Replace('}', ',"x":1}'), $script:CheckOkBody.Replace('}', ',"version":1}'))) {
        Invoke-LoginCheckScenario -Name 'identity 异常响应' -Handler {
            param($req)
            if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Body $script:InfoOkBody }
            return New-JsonResponse -Body $badBody
        } -ExpectedRequests 2 -StatusPattern '格式|严格' -BadgePattern '实例核验响应异常'
    }

    # 3.5 网络连接失败（关闭的本地端口，不依赖外部网络）
    $deadListener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $deadListener.Start()
    $deadPort = ([System.Net.IPEndPoint]$deadListener.LocalEndpoint).Port
    $deadListener.Stop()
    $ui = New-ConsoleLoginWindow -InitialAddress ('http://127.0.0.1:' + $deadPort)
    $script:ActiveUi = $ui
    Invoke-ConsoleLoginTestConnection -Ui $ui
    $done = Invoke-ServerPump -Server $server -Handler { param($req) return New-JsonResponse -Status 500 -Body '{}' } -Done { ($script:ActiveUi.State.Busy -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '不可连接端口应快速失败'
    Assert-True (-not $ui.State.Verified) '网络连接失败不得通过核验'
    Assert-Match $ui.Controls.StatusLabel.Text '网络连接失败' '网络连接失败应有明确提示'
    Assert-Match $ui.Controls.VerifyBadge.Text '网络' '网络连接失败徽标应区分'
    $ui.Form.Dispose()

    # 3.6 登录失败：缺回显/错回显/401/409/503
    $loginFailureCases = @(
        @{ Name = '登录缺回显头'; Status = 200; Echo = $null; Body = ('{"token":"' + $script:FakeToken + '","expires_at":"2099-01-01T00:00:00+00:00","username":"admin_demo","version":1}'); StatusPattern = '回显|校验头'; BadgePattern = '回显' },
        @{ Name = '登录错回显头'; Status = 200; Echo = $script:OtherCode; Body = ('{"token":"' + $script:FakeToken + '","expires_at":"2099-01-01T00:00:00+00:00","username":"admin_demo","version":1}'); StatusPattern = '回显|校验头'; BadgePattern = '回显' },
        @{ Name = '登录 401 账号不可用'; Status = 401; Echo = $null; Body = '{"detail":{"code":"login_failed","message":"用户名或密码错误"}}'; StatusPattern = '账号不可用'; BadgePattern = '账号不可用' },
        @{ Name = '登录 409 实例不匹配'; Status = 409; Echo = $null; Body = '{"detail":{"code":"instance_mismatch"}}'; StatusPattern = 'HTTP 409'; BadgePattern = '实例不匹配' },
        @{ Name = '登录 503 实例校验不可用'; Status = 503; Echo = $null; Body = '{}'; StatusPattern = 'HTTP 503'; BadgePattern = '实例校验暂不可用' }
    )
    foreach ($case in $loginFailureCases) {
        $ui = New-PreparedVerifiedLoginUi
        $script:ActiveUi = $ui
        $server.RequestLog.Clear()
        $caseCopy = $case
        $script:ScenarioHandler = {
            param($req)
            $headers = @{}
            if ($null -ne $caseCopy.Echo) { $headers['X-Gaoshu-Instance-Fingerprint'] = [string]$caseCopy.Echo }
            return New-JsonResponse -Status ([int]$caseCopy.Status) -Body ([string]$caseCopy.Body) -Headers $headers
        }
        Invoke-ConsoleLoginSubmit -Ui $ui
        $done = Invoke-ServerPump -Server $server -Handler $script:ScenarioHandler -Done { ($script:ActiveUi.State.Busy -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
        Assert-True $done ($case.Name + '：请求应结束')
        Assert-True (-not $ui.State.Authenticated) ($case.Name + '：不得登录成功')
        Assert-True ($null -eq $ui.State.Session) ($case.Name + '：不得保留会话')
        Assert-True (-not $ui.State.Verified) ($case.Name + '：应清空验证状态')
        Assert-Equal '' $ui.Controls.PasswordBox.Text ($case.Name + '：应清空密码')
        Assert-Equal '' $ui.Controls.UsernameBox.Text ($case.Name + '：应清空用户名')
        Assert-Match $ui.Controls.StatusLabel.Text $case.StatusPattern ($case.Name + '：状态提示应区分')
        Assert-Match $ui.Controls.VerifyBadge.Text $case.BadgePattern ($case.Name + '：徽标应区分')
        Assert-Equal 1 $server.RequestLog.Count ($case.Name + '：应只发一次登录请求')
        Assert-Equal $script:Code $server.RequestLog[0].Headers['X-Gaoshu-Instance-Fingerprint'] ($case.Name + '：登录请求仍应带实例头')
        Assert-True (-not $ui.Controls.StatusLabel.Text.Contains('login_failed')) ($case.Name + '：不得回显服务端原始错误体')
        Test-ControlTextsExclude -Form $ui.Form -Forbidden $script:FakeToken -Message ($case.Name + '：不得显示令牌')
        $ui.Form.Dispose()
    }

    # 3.7 真实窗口流程：复用、跨地址、换库及登录提交时的重新检查。
    function Connect-TestUi {
        param($Endpoint, $Fingerprint)
        $Endpoint.RequestLog.Clear()
        $ui = New-ConsoleLoginWindow -InitialAddress ($Endpoint.Origin + '/')
        Invoke-ConsoleLoginTestConnection -Ui $ui
        $done = Invoke-ServerPump -Server $Endpoint -Handler {
            param($req)
            if ($req.Path -eq '/api/admin-directory/info') { return New-JsonResponse -Body $script:InfoOkBody }
            return New-JsonResponse -Body ($script:CheckOkBody.Replace($script:Code, $Fingerprint))
        } -Done { -not $ui.State.Busy }
        Assert-True ($done -and $Endpoint.RequestLog.Count -eq 2) '应完成两次匿名请求'
        return $ui
    }
    function Submit-TestUi {
        param($Ui, $Endpoint, $Fingerprint, $Mode)
        $Ui.Controls.UsernameBox.Text = 'admin_demo'
        $Ui.Controls.PasswordBox.Text = 'SyntheticPass_123!'
        Invoke-ConsoleLoginSubmit -Ui $Ui
        $done = Invoke-ServerPump -Server $Endpoint -Handler {
            param($req)
            Assert-Equal $Fingerprint $req.Headers['X-Gaoshu-Instance-Fingerprint'] '登录请求必须使用刚核验的指纹'
            $response = & $loginHandler $req
            $response.Headers['X-Gaoshu-Instance-Fingerprint'] = $Fingerprint
            switch ($Mode) {
                'unauthorized' { $response.Status = 401 }
                'malformed' { $response.Body = '{}' }
                'wrong' { $response.Headers['X-Gaoshu-Instance-Fingerprint'] = $script:Code }
                'mixed' { $response.Headers['X-Gaoshu-Instance'] = 'obsolete' }
                'duplicate' { $response.Headers['X-Gaoshu-Instance-Fingerprint'] += "`r`nX-Gaoshu-Instance-Fingerprint: $Fingerprint" }
            }
            return $response
        } -Done { -not $Ui.State.Busy }
        Assert-True ($done -and $Endpoint.RequestLog.Count -eq 3) '已核验后才应提交一次登录'
    }
    Assert-Equal $script:Code (Read-ConsolePin $pinPath) '错误响应不能破坏旧绑定'
    $ui = Connect-TestUi $server $script:Code
    Assert-True ($ui.State.Verified -and $script:PromptCount -eq 0) '相同地址和指纹应自动复用'
    $ui.Form.Dispose()
    $second = Start-SyntheticServer
    try {
        $ui = Connect-TestUi $second $script:OtherCode
        Assert-True ($ui.State.Verified -and $script:PromptCount -eq 0) '新端口应独立首次核验'
        Submit-TestUi $ui $second $script:OtherCode 'unauthorized'
        $secondPath = Get-ConsolePinPath $second.Origin
        Assert-True (-not $ui.State.Authenticated -and -not [IO.File]::Exists($secondPath)) '首次登录失败不绑定'
        $ui.Form.Dispose()
        $ui = Connect-TestUi $second $script:OtherCode
        Submit-TestUi $ui $second $script:OtherCode 'ok'
        Assert-Equal $script:OtherCode (Read-ConsolePin $secondPath) '新地址应独立绑定'
        $ui.Form.Dispose()
    } finally { $second.Listener.Stop() }
    $ui = Connect-TestUi $server $script:OtherCode
    Assert-True (-not $ui.State.Verified -and $script:PromptCount -eq 1) '换库拒绝不应启用登录'
    Invoke-ConsoleLoginSubmit -Ui $ui
    Assert-True (-not $ui.State.Busy -and $server.RequestLog.Count -eq 2) '拒绝切换后不得提交登录'
    $ui.Form.Dispose()
    $script:Consent = $true
    foreach ($mode in @('unauthorized','malformed','wrong','mixed','duplicate','ok')) {
        $before = $script:PromptCount
        $ui = Connect-TestUi $server $script:OtherCode
        Assert-True ($ui.State.Verified -and $script:PromptCount -eq ($before + 1)) '每次改库都应先确认'
        Assert-Equal $script:Code (Read-ConsolePin $pinPath) '同意切换不应立即修改绑定'
        Submit-TestUi $ui $server $script:OtherCode $mode
        if ($mode -eq 'ok') {
            Assert-True $ui.State.Authenticated '同意切换并登录成功'
            Assert-Equal $script:OtherCode (Read-ConsolePin $pinPath) '登录成功后原子替换旧记录'
        } else {
            Assert-True (-not $ui.State.Authenticated -and -not $ui.State.Verified) ($mode + ' 不能通过登录')
            Assert-Equal $script:Code (Read-ConsolePin $pinPath) ($mode + ' 不能替换绑定')
        }
        $ui.Form.Dispose()
    }
    # 文件独占时必须拒绝核验；允许读取但禁止替换时也不能带着未绑定的会话继续。
    $lock = [IO.File]::Open($pinPath, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)
    try {
        $ui = Connect-TestUi $server $script:OtherCode
        Assert-True (-not $ui.State.Verified) '文件不可读不能按首次使用处理'
        $ui.Form.Dispose()
    } finally { $lock.Dispose() }
    $lock = [IO.File]::OpenRead($pinPath)
    try {
        $ui = Connect-TestUi $server $script:Code
        Submit-TestUi $ui $server $script:Code 'ok'
        Assert-True (-not $ui.State.Authenticated -and -not $ui.State.Verified) '替换失败不得放行'
        Assert-Match $ui.Controls.StatusLabel.Text '无法保存' '写入失败提示检查权限'
        $ui.Form.Dispose()
    } finally { $lock.Dispose() }
    Assert-Equal $script:OtherCode (Read-ConsolePin $pinPath) '原子替换失败不能破坏旧绑定'
    Assert-Equal 2 ([IO.Directory]::GetFiles($script:ConsolePinDirectory)).Count '应只保留两份绑定，不应有日志或临时文件'
    $ui = Connect-TestUi $server $script:OtherCode
    [IO.File]::WriteAllText($pinPath, 'broken')
    Submit-TestUi $ui $server $script:OtherCode 'ok'
    Assert-True (-not $ui.State.Authenticated -and $null -eq $ui.State.Session) '绑定在登录提交时损坏应拒绝建立会话'
    $ui.Form.Dispose()
    $ui = Connect-TestUi $server $script:OtherCode
    Assert-True (-not $ui.State.Verified) '损坏记录不得按首次使用处理'
    Assert-Match $ui.Controls.StatusLabel.Text '记录损坏|无法读取' '读取失败应安全提示'
    Assert-Equal 'broken' ([IO.File]::ReadAllText($pinPath)) '损坏记录不能覆盖'
    $ui.Form.Dispose()

    # ---------- 4. 仪表板：实例展示、只读状态、回显复核、清屏与无学生/筛选区分 ----------
    $script:AdminsBody = '{"page":1,"page_size":50,"total":2,"as_of":"2026-12-21T00:00:00+00:00","summary":{"total":2,"admins":2,"ready":2,"pending":0,"expired":0,"inactive":0,"valid_sessions":0},"items":[{"id":1,"username":"admin_demo","kind":"admin","access":"ready","created_at":"2026-12-01T00:00:00+00:00","last_login_at":null,"plan_expires_at":null,"gate_required":false,"survey_done":false,"share_visits":0,"share_required":0,"has_session":false},{"id":2,"username":"admin_two","kind":"admin","access":"ready","created_at":"2026-12-02T00:00:00+00:00","last_login_at":null,"plan_expires_at":null,"gate_required":false,"survey_done":false,"share_visits":0,"share_required":0,"has_session":false}]}'
    $script:EmptyFilterBody = '{"page":1,"page_size":50,"total":0,"as_of":"2026-12-21T00:00:00+00:00","summary":{"total":2,"admins":2,"ready":2,"pending":0,"expired":0,"inactive":0,"valid_sessions":0},"items":[]}'
    $script:MixedFilterBody = '{"page":1,"page_size":50,"total":0,"as_of":"2026-12-21T00:00:00+00:00","summary":{"total":3,"admins":1,"ready":1,"pending":1,"expired":1,"inactive":0,"valid_sessions":0},"items":[]}'
    $script:UsersStatus = 200
    $script:UsersEcho = 'ok'
    $script:UsersBodyMode = 'admins'
    $script:UsersHandler = {
        param($req)
        if ($req.Path -eq '/api/admin-directory/users') {
            $headers = @{}
            if ($script:UsersEcho -eq 'ok') { $headers['X-Gaoshu-Instance-Fingerprint'] = $script:Code }
            elseif ($script:UsersEcho -eq 'wrong') { $headers['X-Gaoshu-Instance-Fingerprint'] = $script:OtherCode }
            elseif ($script:UsersEcho -eq 'duplicate') { $headers['X-Gaoshu-Instance-Fingerprint'] = $script:Code + "`r`nX-Gaoshu-Instance-Fingerprint: " + $script:Code }
            elseif ($script:UsersEcho -eq 'mixed') { $headers['X-Gaoshu-Instance-Fingerprint'] = $script:Code; $headers['X-Gaoshu-Instance'] = 'obsolete' }
            if ([int]$script:UsersStatus -ne 200) { return New-JsonResponse -Status ([int]$script:UsersStatus) -Body '{"detail":{"code":"synthetic"}}' -Headers $headers }
            $body = switch ($script:UsersBodyMode) {
                'empty' { $script:EmptyFilterBody }
                'mixed' { $script:MixedFilterBody }
                default { $script:AdminsBody }
            }
            return New-JsonResponse -Status 200 -Body $body -Headers $headers
        }
        if ($req.Path -eq '/api/admin-directory/logout') { return New-JsonResponse -Status 200 -Body '{"ok":true}' }
        return New-JsonResponse -Status 404 -Body '{}'
    }

    # 4.1 会话缺少 Instance 应拒绝打开仪表板
    $badSession = New-ConsoleSession -Origin $server.Origin -Token $script:FakeToken -Username 'admin_demo' -ExpiresAt ([DateTimeOffset]::UtcNow.AddMinutes(5))
    $threw = $false
    try { $tmpDash = New-ConsoleDashboardWindow -Session $badSession; $tmpDash.Form.Dispose() } catch { $threw = $true }
    Assert-True $threw '缺少实例核验信息的会话不得打开仪表板'

    # 4.2 管理员占全部 + 只读状态 + 请求头
    $opened = Open-OffscreenDashboard
    Assert-True $opened.Done '仪表板首次显示应自动完成首次查询'
    $dash = $opened.Dash
    $dashSession = $opened.Session
    Assert-Equal '数据实例已核验' $dash.Controls.InstanceLabel.Text '仪表板只应展示核验结果'
    Test-ControlTextsExclude $dash.Form $script:Code '仪表板不应显示指纹'
    Assert-Equal '查询模式' $dash.Controls.ModeLabel.Text '仪表板应展示只读状态'
    Assert-True ($null -ne $dash.Controls.StudentHintLabel) '仪表板应有 StudentHintLabel 控件'
    Assert-Equal $script:Code $dash.State.Session.Instance '仪表板会话应含 Instance'

    $script:UsersStatus = 200; $script:UsersEcho = 'ok'; $script:UsersBodyMode = 'admins'
    $server.RequestLog.Clear()
    $script:ActiveUi = $dash
    Invoke-ConsoleDashboardRefresh -Ui $dash
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '管理员名单刷新应完成'
    Assert-Equal 2 $dash.State.Items.Count '应显示两名管理员'
    Assert-Equal 2 ([long]$dash.State.Summary.total) '汇总总数应为 2'
    Assert-Equal 2 ([long]$dash.State.Summary.admins) '汇总管理员应为 2'
    Assert-True ($dash.State.Summary.ContainsKey('expired') -and $dash.State.Summary.ContainsKey('inactive')) '仍应解析 V1 汇总旧字段'
    Assert-Equal '0' $dash.Controls.SummaryValues['Students'].Text '学生账号统计应为总数减管理员'
    Assert-Equal 4 $dash.Controls.AccessFilter.Items.Count '状态筛选下拉应只有四项'
    Assert-Equal '全部,可使用,待问卷,已停用' ((($dash.Controls.AccessFilter.Items | ForEach-Object { [string]$_ }) -join ',')) '状态筛选下拉文案应正确'
    Assert-True $dash.Controls.Grid.Visible '有数据时应显示表格'
    Assert-True (-not $dash.Controls.StateLabel.Visible) '有数据时应隐藏空状态'
    Assert-True $dash.Controls.StudentHintLabel.Visible '全部为管理员时应显示无学生提示'
    Assert-Match $dash.Controls.StudentHintLabel.Text '暂无学生' '无学生提示应包含暂无学生'
    Assert-Match $dash.Controls.StudentHintLabel.Text '服务器地址' '无学生提示应提醒核对地址'
    Assert-Equal '数据实例已核验' $dash.Controls.InstanceLabel.Text '刷新后仅展示核验结果'
    Assert-Equal '查询模式' $dash.Controls.ModeLabel.Text '刷新后只读状态应保持显示'
    Assert-Equal 1 $server.RequestLog.Count '刷新应发一次 users 请求'
    $usersReq = $server.RequestLog[0]
    Assert-True ($usersReq.Method -eq 'GET' -and $usersReq.Path -eq '/api/admin-directory/users') '应为 GET users'
    Assert-Equal $script:Code $usersReq.Headers['X-Gaoshu-Instance-Fingerprint'] 'users 请求应带实例头'
    Assert-Match $usersReq.Target 'page=1&page_size=50&kind=all&access=all&session=all&q=' 'users 查询参数应保持稳定'
    Assert-Equal ('Bearer ' + $script:FakeToken) $usersReq.Headers['Authorization'] 'users 请求应带 Bearer 令牌'
    Test-ControlTextsExclude -Form $dash.Form -Forbidden $script:FakeToken -Message '仪表板任何控件文本不得出现令牌'

    # 4.3 筛选无结果：与全部为管理员区分
    $script:UsersBodyMode = 'empty'
    $server.RequestLog.Clear()
    $script:ActiveUi = $dash
    Invoke-ConsoleDashboardSearch -Ui $dash
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '空筛选结果刷新应完成'
    Assert-Equal 0 $dash.State.Items.Count '筛选无结果时列表应为空'
    Assert-True (-not $dash.Controls.Grid.Visible) '筛选无结果时应隐藏表格'
    Assert-True $dash.Controls.StateLabel.Visible '筛选无结果时应显示空状态说明'
    Assert-Match $dash.Controls.StateLabel.Text '当前筛选没有符合条件的账号' '空状态应明确是筛选无结果'
    Assert-Match $dash.Controls.StateLabel.Text '全部为管理员' '空状态应说明库内全部为管理员'
    Assert-Match $dash.Controls.StateLabel.Text '暂无学生' '空状态应说明暂无学生'
    Assert-True $dash.Controls.StudentHintLabel.Visible '筛选无结果时无学生提示仍可见'

    # 4.4 混合账号汇总时无学生提示隐藏
    $script:UsersBodyMode = 'mixed'
    $script:ActiveUi = $dash
    Invoke-ConsoleDashboardRefresh -Ui $dash
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '混合账号汇总刷新应完成'
    Assert-True (-not $dash.Controls.StudentHintLabel.Visible) '库内有学生时不应显示无学生提示'
    Assert-Match $dash.Controls.StateLabel.Text '其中管理员 1 个' '混合账号空筛选应显示库内管理员数'
    Assert-Equal '2' $dash.Controls.SummaryValues['Students'].Text '混合数据学生账号统计应为总数减管理员'

    # 4.5 刷新 500 清空旧数据
    $script:UsersBodyMode = 'admins'
    $script:ActiveUi = $dash
    Invoke-ConsoleDashboardRefresh -Ui $dash
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '重新加载名单应完成'
    Assert-Equal 2 $dash.State.Items.Count '重新加载后应有数据'
    $script:UsersStatus = 500
    $script:ActiveUi = $dash
    Invoke-ConsoleDashboardRefresh -Ui $dash
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
    Assert-True $done '500 刷新应结束'
    Assert-True (-not $dash.State.Exiting) '普通 500 应留在仪表板提示'
    Assert-Equal 0 $dash.State.Items.Count '刷新失败应清空旧数据'
    Assert-Equal 0 $dash.Controls.Grid.Rows.Count '刷新失败应清空表格行'
    Assert-True $dash.Controls.StateLabel.Visible '刷新失败应显示清屏说明'
    Assert-Match $dash.Controls.StateLabel.Text '当前未显示账号数据' '刷新失败应说明未显示旧数据'
    Assert-True $dash.Controls.NoticePanel.Visible '刷新失败应显示提示条'
    Assert-True (-not $dash.Controls.StudentHintLabel.Visible) '清屏后无学生提示应隐藏'
    $script:UsersStatus = 200
    Close-OffscreenDashboard -Dash $dash

    # 4.6 刷新缺少/不匹配回显头 -> 清屏并退回重验
    foreach ($echoMode in @('missing', 'wrong', 'duplicate', 'mixed')) {
        $opened = Open-OffscreenDashboard
        $dash = $opened.Dash
        $dashSession = $opened.Session
        $script:UsersStatus = 200
        $script:UsersBodyMode = 'admins'
        $script:UsersEcho = $echoMode
        $server.RequestLog.Clear()
        $script:ActiveUi = $dash
        Invoke-ConsoleDashboardRefresh -Ui $dash
        $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
        Assert-True $done ('刷新回显 ' + $echoMode + '：应结束')
        Assert-True $dash.State.Exiting ('刷新回显 ' + $echoMode + '：应退回登录重验')
        Assert-Equal 'Reverify' $dash.State.EndReason ('刷新回显 ' + $echoMode + '：EndReason 应为 Reverify')
        Assert-True ($null -eq $dash.State.Session) ('刷新回显 ' + $echoMode + '：应清空会话')
        Assert-Equal 0 $dash.State.Items.Count ('刷新回显 ' + $echoMode + '：不得显示名单')
        Assert-Match $dash.State.NextNotice '回显|校验头' ('刷新回显 ' + $echoMode + '：应说明回显校验失败')
        Assert-Equal $server.Origin $dash.State.NextAddress ('刷新回显 ' + $echoMode + '：应保留地址')
        Assert-True ($null -eq $dashSession.Token) ('刷新回显 ' + $echoMode + '：会话令牌应清除')
        Close-OffscreenDashboard -Dash $dash
    }

    # 4.7 刷新 409/503/404 -> 清屏并退回重验；401 -> Expired
    $statusCases = @(
        @{ Status = 409; Reason = 'Reverify'; Pattern = '409' },
        @{ Status = 503; Reason = 'Reverify'; Pattern = '503' },
        @{ Status = 404; Reason = 'Reverify'; Pattern = '404' },
        @{ Status = 401; Reason = 'Expired'; Pattern = '登录状态已失效' }
    )
    foreach ($case in $statusCases) {
        $opened = Open-OffscreenDashboard
        $dash = $opened.Dash
        $dashSession = $opened.Session
        $script:UsersStatus = [int]$case.Status
        $script:UsersEcho = 'ok'
        $script:ActiveUi = $dash
        Invoke-ConsoleDashboardRefresh -Ui $dash
        $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($script:ActiveUi.State.Loading -eq $false) -and ($null -eq $script:ActiveUi.State.ActiveOperation) }
        Assert-True $done ('刷新 ' + $case.Status + '：应结束')
        Assert-True $dash.State.Exiting ('刷新 ' + $case.Status + '：应离开仪表板')
        Assert-Equal $case.Reason $dash.State.EndReason ('刷新 ' + $case.Status + '：EndReason 应正确')
        Assert-True ($null -eq $dash.State.Session) ('刷新 ' + $case.Status + '：应清空会话')
        Assert-Equal 0 $dash.State.Items.Count ('刷新 ' + $case.Status + '：应清空名单')
        Assert-Match $dash.State.NextNotice $case.Pattern ('刷新 ' + $case.Status + '：提示应区分状态')
        Close-OffscreenDashboard -Dash $dash
    }

    # 4.8 退出登录：不带实例头，清空本地会话
    $opened = Open-OffscreenDashboard
    $dash = $opened.Dash
    $dashSession = $opened.Session
    $script:UsersEcho = 'ok'
    $server.RequestLog.Clear()
    $script:ActiveUi = $dash
    Start-ConsoleDashboardLogout -Ui $dash -Reason 'LoggedOut' -Notice '已退出登录' -TimeoutMs 2000 -ForAppExit $false
    $done = Invoke-ServerPump -Server $server -Handler $script:UsersHandler -Done { ($null -eq $script:ActiveUi.State.Session) -and [bool]$script:ActiveUi.State.AllowClose }
    Assert-True $done '退出请求应完成'
    Assert-Equal 1 $server.RequestLog.Count '退出应只发一次请求'
    $logoutReq = $server.RequestLog[0]
    Assert-True ($logoutReq.Method -eq 'POST' -and $logoutReq.Path -eq '/api/admin-directory/logout') '退出应为 POST logout'
    Assert-Equal ('Bearer ' + $script:FakeToken) $logoutReq.Headers['Authorization'] '退出请求应带 Bearer 令牌'
    Assert-True (-not $logoutReq.Headers.ContainsKey('X-Gaoshu-Instance-Fingerprint')) '退出请求不得带实例头'
    Assert-True ($null -eq $dash.State.Session) '退出后会话应为空'
    Assert-True ($null -eq $dashSession.Token -and $null -eq $dashSession.Instance -and $null -eq $dashSession.Origin) '退出后应清除本地会话字段'
    Test-ControlTextsExclude -Form $dash.Form -Forbidden $script:FakeToken -Message '退出后表单文本不得残留令牌'
    Close-OffscreenDashboard -Dash $dash

    # ---------- 5. WinForms 控件布局（仅离屏不可见窗体，不产生可见前台窗口） ----------
    $layoutUi = New-ConsoleLoginWindow -InitialAddress 'https://example.test'
    $layoutForm = $layoutUi.Form
    $layoutForm.ShowInTaskbar = $false
    $layoutForm.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $layoutForm.Location = [System.Drawing.Point]::new(-32000, -32000)
    $layoutForm.Opacity = 0
    $layoutForm.Show()
    [System.Windows.Forms.Application]::DoEvents()
    $layoutForm.PerformLayout()
    try {
        Assert-True ($layoutForm.Visible -and $layoutForm.Opacity -eq 0) '布局测试窗体应不可见'
        Assert-True (-not $layoutUi.Controls.UsernameBox.Enabled -and -not $layoutUi.Controls.PasswordBox.Enabled) '布局初始状态下凭据输入应禁用'
        Assert-True (-not $layoutUi.Controls.AddressBox.ReadOnly) '初始地址可编辑'
        Assert-True (-not $layoutUi.Controls.ContainsKey('InstanceBox')) '不应有手填实例控件'
        Test-ControlTextsExclude $layoutForm '实例码' '不应要求手填实例码'
        $names = @('AddressBox', 'TestButton', 'VerifyBadge', 'UsernameBox', 'PasswordBox', 'StatusLabel', 'LoginButton', 'HelpButton')
        $bounds = @{}
        foreach ($nm in $names) {
            $ctrl = $layoutUi.Controls[$nm]
            Assert-True $ctrl.Visible ('控件 ' + $nm + ' 应可见')
            $screenRect = $ctrl.RectangleToScreen([System.Drawing.Rectangle]::new(0, 0, $ctrl.Width, $ctrl.Height))
            $b = $layoutForm.RectangleToClient($screenRect)
            $bounds[$nm] = $b
            Assert-True ($b.X -ge 0 -and $b.Y -ge 0 -and ($b.X + $b.Width) -le $layoutForm.ClientSize.Width -and ($b.Y + $b.Height) -le $layoutForm.ClientSize.Height) ('控件 ' + $nm + ' 应完全位于登录窗体内')
            Assert-True ($b.Width -gt 0 -and $b.Height -gt 0) ('控件 ' + $nm + ' 应有有效尺寸')
        }
        Assert-True ($bounds['AddressBox'].Bottom -le $bounds['VerifyBadge'].Top -and $bounds['AddressBox'].Right -le $bounds['TestButton'].Left) '地址、测试按钮及核验结果不得重叠'
        Assert-True ($bounds['PasswordBox'].Bottom -le $bounds['StatusLabel'].Top) '密码框与状态标签不得重叠'
        Assert-True ($bounds['StatusLabel'].Bottom -le $bounds['LoginButton'].Top) '状态标签与登录按钮不得重叠'
        Assert-True ($bounds['LoginButton'].Bottom -le $bounds['HelpButton'].Top) '登录按钮与帮助按钮不得重叠'

        # 验证后锁定与更改配置解锁
        $layoutUi.State.Verified = $true
        $layoutUi.State.Origin = 'https://example.test'
        $layoutUi.State.Instance = $script:Code
        Update-ConsoleLoginUi -Ui $layoutUi
        Assert-True $layoutUi.Controls.AddressBox.ReadOnly '核验后锁定地址'
        Assert-True ($layoutUi.Controls.UsernameBox.Enabled -and $layoutUi.Controls.PasswordBox.Enabled) '布局验证后凭据输入应启用'
        Assert-True (-not $layoutUi.Controls.TestButton.Visible -and $layoutUi.Controls.ChangeAddressButton.Visible) '布局验证后按钮应切换为更改配置'
        $layoutUi.Controls.UsernameBox.Text = 'admin_demo'
        $layoutUi.Controls.PasswordBox.Text = 'SyntheticPass_123!'
        Assert-True $layoutUi.Controls.LoginButton.Enabled '布局下凭据齐备后登录按钮应启用'
        Invoke-ConsoleLoginChangeAddress -Ui $layoutUi
        Assert-True (-not $layoutUi.State.Verified -and -not $layoutUi.Controls.AddressBox.ReadOnly) '更改配置后应解锁并回到未验证'
        Assert-True (-not $layoutUi.Controls.UsernameBox.Enabled -and -not $layoutUi.Controls.PasswordBox.Enabled -and -not $layoutUi.Controls.LoginButton.Enabled) '更改配置后凭据控件应禁用'
        Assert-Equal '' $layoutUi.Controls.UsernameBox.Text '更改配置后应清空用户名'
        Assert-Equal '' $layoutUi.Controls.PasswordBox.Text '更改配置后应清空密码'
    } finally {
        $layoutForm.Hide()
        $layoutForm.Dispose()
    }

    # 5.2 仪表板离屏不可见布局与初始自动查询
    $openedLayout = Open-OffscreenDashboard
    $dash = $openedLayout.Dash
    Assert-True $openedLayout.Done '仪表板首次显示应自动完成首次查询'
    Assert-True $dash.Form.Visible -and $dash.Form.Opacity -eq 0 '仪表板布局测试窗体应不可见'
    $dashForm = $dash.Form
    foreach ($nm in @('InstanceLabel', 'ModeLabel', 'StudentHintLabel')) {
        $ctrl = $dash.Controls[$nm]
        Assert-True $ctrl.Visible ('仪表板控件 ' + $nm + ' 应可见')
        $screenRect = $ctrl.RectangleToScreen([System.Drawing.Rectangle]::new(0, 0, $ctrl.Width, $ctrl.Height))
        $b = $dashForm.RectangleToClient($screenRect)
        Assert-True ($b.Width -gt 0 -and $b.Height -gt 0) ('仪表板控件 ' + $nm + ' 应有有效尺寸')
        Assert-True ($b.X -ge 0 -and $b.Y -ge 0 -and ($b.X + $b.Width) -le $dashForm.ClientSize.Width -and ($b.Y + $b.Height) -le $dashForm.ClientSize.Height) ('仪表板控件 ' + $nm + ' 应位于窗体内')
    }
    Assert-Match $dash.Controls.StudentHintLabel.Text '暂无学生' '仪表板布局下无学生提示文案应正确'
    Assert-Equal 2 $dash.State.Items.Count '仪表板初始自动查询应加载管理员名单'
    Close-OffscreenDashboard -Dash $dash
}
finally {
    if ($null -ne $script:Server -and $null -ne $script:Server.Listener) {
        try { $script:Server.Listener.Stop() } catch { }
    }
    if ([IO.Directory]::Exists($testRoot) -and $testRoot -ceq [IO.Path]::GetFullPath([IO.Path]::Combine([IO.Path]::GetTempPath(), $tempName)) -and $tempName -cmatch '^gaoshu-console-[0-9a-f]{32}$') {
        [IO.Directory]::Delete($testRoot, $true)
    }
}

# ---------- 6. 汇总 ----------
if ($script:Failures.Count -gt 0) {
    Write-Output ('FAIL: ' + $script:Failures.Count + ' failure(s) / ' + $script:AssertCount + ' assertions')
    foreach ($f in $script:Failures) { Write-Output (' - ' + $f) }
    exit 1
}
Write-Output ('PASS: ' + $script:AssertCount + ' assertions; BOM/解析/布局/合成协议/回显/错误清屏/无学生区分 全部通过')
exit 0
