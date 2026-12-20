# 高数 AI · 在线账号管理（独立桌面工具）
# Windows PowerShell 5.1 / WinForms / 内置 .NET
# 本文件可被 dot-source 做窗体测试；直接运行时才进入消息循环。

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Web.Extensions
Add-Type -AssemblyName System.Net.Http

$script:ConsoleServiceName = 'gaoshu-ai-study'
$script:ConsoleApiVersion = 1
$script:ConsoleDefaultAddress = ''
$script:ConsoleLinkCheckPath = '/api/study-link/v1/identity'
$script:ConsoleInstanceHeader = 'X-Gaoshu-Instance-Fingerprint'
$script:ConsolePinDirectory = [IO.Path]::Combine($env:LOCALAPPDATA, 'GaoshuAI\AdminConsole\instances')
$script:ConsolePageSize = 50
$script:ConsoleMaxQueryLength = 64
$script:ConsoleKindValues = @('all', 'admin', 'test', 'trial', 'paid', 'forever', 'free')
$script:ConsoleKindLabels = @('全部', '管理员', '测试服（历史）', '试用（历史）', '付费（历史）', '本体免费', '未开通（历史）')
$script:ConsoleAccessValues = @('all', 'ready', 'pending', 'expired', 'inactive')
$script:ConsoleAccessLabels = @('全部', '可使用', '待问卷', '已到期（历史）', '已停用')
$script:ConsoleAccessFilterValues = @('all', 'ready', 'pending', 'inactive')
$script:ConsoleAccessFilterLabels = @('全部', '可使用', '待问卷', '已停用')
$script:ConsoleSessionValues = @('all', 'valid', 'none')
$script:ConsoleSessionLabels = @('全部', '有效', '无')

$script:ConsolePalette = @{
    Bg = '#F2F6FA'; Surface = '#FFFFFF'; Navy = '#0B2239'; Navy2 = '#143750'; NavyLine = '#31536B';
    Ink = '#15283C'; Muted = '#5A7084'; Soft = '#8499AB'; Line = '#D8E4EC'; LineSoft = '#E8EFF4';
    Teal = '#0E8F8B'; TealDark = '#0A6E6B'; TealSoft = '#E4F4F3'; TealPale = '#F0FAF9';
    Amber = '#A45A08'; AmberBg = '#FFF5E6'; Error = '#B33A32'; ErrorBg = '#FFF1EF';
    SlateBg = '#EEF3F7'; HeaderText = '#BFE0E8'; HeaderAccent = '#8DE0D5';
    Selection = '#D6EEEF'; RowAlt = '#F7FAFC'; DisabledBg = '#EEF3F6'; DisabledText = '#7D909F'
}

function Get-ConsoleColor {
    param([Parameter(Mandatory)][string]$Hex)
    return [System.Drawing.ColorTranslator]::FromHtml($Hex)
}

function Get-ConsoleFontFamilyName {
    if ($script:ConsoleFontFamilyName) { return $script:ConsoleFontFamilyName }
    $names = @()
    $collection = New-Object System.Drawing.Text.InstalledFontCollection
    try { $names = @($collection.Families | ForEach-Object { $_.Name }) } finally { $collection.Dispose() }
    if ($names -contains 'Microsoft YaHei UI') { $script:ConsoleFontFamilyName = 'Microsoft YaHei UI' }
    elseif ($names -contains 'Microsoft YaHei') { $script:ConsoleFontFamilyName = 'Microsoft YaHei' }
    else { $script:ConsoleFontFamilyName = 'Microsoft Sans Serif' }
    return $script:ConsoleFontFamilyName
}

function New-ConsoleFont {
    param([single]$Size = 9.5, [bool]$Bold = $false)
    $style = if ($Bold) { [System.Drawing.FontStyle]::Bold } else { [System.Drawing.FontStyle]::Regular }
    return [System.Drawing.Font]::new((Get-ConsoleFontFamilyName), $Size, $style, [System.Drawing.GraphicsUnit]::Point)
}

function Set-ConsoleWindowWithinScreen {
    param([Parameter(Mandatory)]$Form)
    if ($Form.WindowState -eq [System.Windows.Forms.FormWindowState]::Maximized) { return }
    $wa = [System.Windows.Forms.Screen]::FromControl($Form).WorkingArea
    $margin = 20
    $changed = $false
    $newW = $Form.Width
    $newH = $Form.Height
    if ($newW -gt ($wa.Width - $margin)) { $newW = [Math]::Max(360, $wa.Width - $margin); $changed = $true }
    if ($newH -gt ($wa.Height - $margin)) { $newH = [Math]::Max(320, $wa.Height - $margin); $changed = $true }
    if ($changed) {
        $Form.Size = [System.Drawing.Size]::new($newW, $newH)
        $Form.Location = [System.Drawing.Point]::new($wa.Left + [int](($wa.Width - $newW) / 2), $wa.Top + [int](($wa.Height - $newH) / 2))
    }
}

function New-ConsoleLabel {
    param(
        [string]$Text = '',
        [System.Drawing.Font]$Font = $null,
        [string]$ForeColor = '#15283C',
        [string]$BackColor = '#FFFFFF',
        [System.Windows.Forms.DockStyle]$Dock = [System.Windows.Forms.DockStyle]::None,
        [System.Drawing.ContentAlignment]$TextAlign = [System.Drawing.ContentAlignment]::MiddleLeft,
        [bool]$AutoSize = $false,
        [System.Windows.Forms.Padding]$Margin = [System.Windows.Forms.Padding]::Empty,
        [System.Windows.Forms.Padding]$Padding = [System.Windows.Forms.Padding]::Empty,
        [bool]$AutoEllipsis = $false
    )
    $label = [System.Windows.Forms.Label]::new()
    $label.Text = $Text
    if ($null -ne $Font) { $label.Font = $Font }
    $label.ForeColor = Get-ConsoleColor $ForeColor
    $label.BackColor = Get-ConsoleColor $BackColor
    $label.TextAlign = $TextAlign
    $label.AutoSize = $AutoSize
    $label.UseMnemonic = $false
    $label.Margin = $Margin
    $label.Padding = $Padding
    $label.AutoEllipsis = $AutoEllipsis
    if ($Dock -ne [System.Windows.Forms.DockStyle]::None) { $label.Dock = $Dock }
    return $label
}

function Set-ConsoleButtonState {
    param(
        [Parameter(Mandatory)]$Button,
        [bool]$Enabled,
        [ValidateSet('Primary', 'Secondary', 'Ghost')][string]$Style = 'Secondary'
    )
    $pal = $script:ConsolePalette
    $Button.Enabled = $Enabled
    if ($Style -eq 'Primary') {
        if ($Enabled) {
            $Button.BackColor = Get-ConsoleColor $pal.Teal
            $Button.ForeColor = Get-ConsoleColor $pal.Surface
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor $pal.Teal
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor $pal.TealDark
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor $pal.TealDark
        } else {
            $Button.BackColor = Get-ConsoleColor '#B7D8D6'
            $Button.ForeColor = Get-ConsoleColor '#FFFFFF'
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor '#B7D8D6'
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor '#B7D8D6'
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor '#B7D8D6'
        }
    } elseif ($Style -eq 'Ghost') {
        if ($Enabled) {
            $Button.BackColor = Get-ConsoleColor $pal.Navy2
            $Button.ForeColor = Get-ConsoleColor $pal.Surface
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor '#3A5B73'
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor '#1B4763'
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor '#1F5270'
        } else {
            $Button.BackColor = Get-ConsoleColor $pal.Navy2
            $Button.ForeColor = Get-ConsoleColor '#7F9CB0'
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor $pal.NavyLine
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor $pal.Navy2
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor $pal.Navy2
        }
    } else {
        if ($Enabled) {
            $Button.BackColor = Get-ConsoleColor $pal.Surface
            $Button.ForeColor = Get-ConsoleColor $pal.Ink
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor $pal.Line
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor $pal.TealPale
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor $pal.TealSoft
        } else {
            $Button.BackColor = Get-ConsoleColor $pal.DisabledBg
            $Button.ForeColor = Get-ConsoleColor $pal.DisabledText
            $Button.FlatAppearance.BorderColor = Get-ConsoleColor $pal.Line
            $Button.FlatAppearance.MouseOverBackColor = Get-ConsoleColor $pal.DisabledBg
            $Button.FlatAppearance.MouseDownBackColor = Get-ConsoleColor $pal.DisabledBg
        }
    }
}

function New-ConsoleButton {
    param(
        [Parameter(Mandatory)][string]$Text,
        [ValidateSet('Primary', 'Secondary', 'Ghost')][string]$Style = 'Secondary',
        [int]$Width = 96,
        [int]$Height = 34,
        [bool]$Bold = $false
    )
    $button = [System.Windows.Forms.Button]::new()
    $button.Text = $Text
    $button.Font = New-ConsoleFont -Size 9.5 -Bold $Bold
    $button.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $button.FlatAppearance.BorderSize = 1
    $button.UseVisualStyleBackColor = $false
    $button.UseMnemonic = $false
    $button.Cursor = [System.Windows.Forms.Cursors]::Hand
    $button.AutoSize = $false
    $button.Size = [System.Drawing.Size]::new($Width, $Height)
    $button.MinimumSize = [System.Drawing.Size]::new($Width, $Height)
    $button.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
    Set-ConsoleButtonState -Button $button -Enabled $true -Style $Style
    return $button
}

function New-ConsoleTextBox {
    param(
        [int]$Height = 32,
        [int]$MaxLength = 128,
        [bool]$Password = $false,
        [single]$FontSize = 10.5
    )
    $box = [System.Windows.Forms.TextBox]::new()
    $box.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $box.Font = New-ConsoleFont -Size $FontSize
    $box.ForeColor = Get-ConsoleColor $script:ConsolePalette.Ink
    $box.BackColor = Get-ConsoleColor $script:ConsolePalette.Surface
    $box.MaxLength = $MaxLength
    $box.AutoSize = $false
    $box.Height = $Height
    $box.UseSystemPasswordChar = $Password
    $box.ShortcutsEnabled = $true
    return $box
}

function New-ConsoleComboBox {
    param([string[]]$Items, [int]$Width = 96)
    $combo = [System.Windows.Forms.ComboBox]::new()
    $combo.DropDownStyle = [System.Windows.Forms.ComboBoxStyle]::DropDownList
    $combo.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $combo.Font = New-ConsoleFont -Size 9.5
    $combo.ForeColor = Get-ConsoleColor $script:ConsolePalette.Ink
    $combo.BackColor = Get-ConsoleColor $script:ConsolePalette.Surface
    $combo.Width = $Width
    $combo.IntegralHeight = $false
    $combo.MaxDropDownItems = 8
    [void]$combo.Items.AddRange([object[]]$Items)
    $combo.SelectedIndex = 0
    return $combo
}

function Test-ConsoleServerAddress {
    param([AllowNull()][AllowEmptyString()][string]$Address)
    $fail = {
        param([string]$Message)
        return [pscustomobject]@{ Ok = $false; Origin = $null; Message = $Message }
    }
    if ($null -eq $Address) { return (& $fail '请输入学习服务器地址。') }
    $raw = $Address.Trim()
    if ($raw.Length -eq 0) { return (& $fail '请输入学习服务器地址。') }
    if ($raw.Length -gt 512) { return (& $fail '服务器地址过长。') }
    if ($raw -match '[\x00-\x20\x7F\\]') { return (& $fail '地址格式不正确，请填写学习服务器根地址。') }
    $pattern = '^(?<scheme>https?)://(?<host>\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)(?::(?<port>[0-9]{1,5}))?/?$'
    $m = [regex]::Match($raw, $pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    if (-not $m.Success) { return (& $fail '地址须为服务器根地址（例如 https://example.com），不能包含路径、查询、片段或用户信息。') }
    $scheme = $m.Groups['scheme'].Value.ToLowerInvariant()
    $hostRaw = $m.Groups['host'].Value
    $portGroup = $m.Groups['port']
    $port = -1
    if ($portGroup.Success) {
        $port = 0
        if (-not [int]::TryParse($portGroup.Value, [ref]$port) -or $port -lt 1 -or $port -gt 65535) { return (& $fail '服务器端口无效。') }
        if ($portGroup.Value.Length -gt 1 -and $portGroup.Value.StartsWith('0')) { return (& $fail '服务器端口无效。') }
    }
    $hostBare = ''
    if ($hostRaw.StartsWith('[')) {
        $inner = $hostRaw.Substring(1, $hostRaw.Length - 2)
        $ip = $null
        if (-not [System.Net.IPAddress]::TryParse($inner, [ref]$ip) -or $ip.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetworkV6) { return (& $fail '服务器地址格式不正确。') }
        if ($inner -ne $ip.ToString()) { return (& $fail '服务器地址格式不正确。') }
        $hostNorm = '[' + $inner.ToLowerInvariant() + ']'
        $hostBare = $inner.ToLowerInvariant()
        if ($scheme -eq 'http' -and $hostBare -ne '::1') { return (& $fail '仅本机回环地址可使用 http；其他服务器必须使用 https://。') }
    } else {
        $hostNorm = $hostRaw.ToLowerInvariant()
        if ($hostNorm.Length -gt 253 -or $hostNorm.Contains('..')) { return (& $fail '服务器地址格式不正确。') }
        foreach ($label in $hostNorm.Split('.')) {
            if ($label.Length -lt 1 -or $label.Length -gt 63 -or $label -notmatch '^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$') { return (& $fail '服务器地址格式不正确。') }
        }
        if ($hostNorm -match '^[0-9.]+$') {
            $ip = $null
            if (-not [System.Net.IPAddress]::TryParse($hostNorm, [ref]$ip) -or $ip.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork -or $ip.ToString() -ne $hostNorm) { return (& $fail '服务器地址格式不正确。') }
        }
        if ($scheme -eq 'http' -and $hostNorm -ne '127.0.0.1' -and $hostNorm -ne 'localhost') { return (& $fail '仅本机回环地址可使用 http；其他服务器必须使用 https://。') }
    }
    $authority = if ($portGroup.Success) { '{0}:{1}' -f $hostNorm, $port } else { $hostNorm }
    $canonical = '{0}://{1}' -f $scheme, $authority
    $uri = $null
    if (-not [Uri]::TryCreate($canonical, [UriKind]::Absolute, [ref]$uri) -or $uri.Scheme -ne $scheme -or $uri.UserInfo.Length -gt 0 -or $uri.Query.Length -gt 0 -or $uri.Fragment.Length -gt 0 -or $uri.AbsolutePath -ne '/' -or -not $uri.Host -or $uri.HostNameType -eq [UriHostNameType]::Unknown) { return (& $fail '服务器地址格式不正确。') }
    if ($uri.HostNameType -eq [UriHostNameType]::IPv6) {
        $uriIp = $null
        if (-not [System.Net.IPAddress]::TryParse($uri.Host.Trim('[', ']'), [ref]$uriIp) -or $uriIp.ToString().ToLowerInvariant() -ne $hostBare) { return (& $fail '服务器地址格式不正确。') }
    } elseif ($uri.Host.ToLowerInvariant() -ne $hostNorm) {
        return (& $fail '服务器地址格式不正确。')
    }
    if ($scheme -eq 'http' -and -not $uri.IsLoopback) { return (& $fail '仅本机回环地址可使用 http；其他服务器必须使用 https://。') }
    return [pscustomobject]@{ Ok = $true; Origin = $uri.GetLeftPart([UriPartial]::Authority); Message = '' }
}

function Test-ConsoleIsDictionary {
    param($Value)
    return ($Value -is [System.Collections.IDictionary])
}

function Test-ConsoleHasKey {
    param($Object, [string]$Key)
    if ($Object -isnot [System.Collections.IDictionary]) { return $false }
    if ($Object -is [System.Collections.Generic.Dictionary[string, object]]) { return $Object.ContainsKey($Key) }
    return $Object.Contains($Key)
}

function ConvertFrom-ConsoleJsonText {
    param([Parameter(Mandatory)][string]$Text, [int]$FlatFields = 0)
    # 内置反序列化器会合并重复字段，并接受非标准引号。握手与登录只允许固定数量的简单字段。
    if ($FlatFields) {
        $str = '"(?>[^"\\\x00-\x1f]+|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"'
        $field = $str + '\s*:\s*(?:' + $str + '|true|false|null|-?(?:0|[1-9][0-9]*))'
        $pattern = '\A\s*\{\s*' + $field + '(?:\s*,\s*' + $field + '){' + ($FlatFields - 1) + '}\s*\}\s*\z'
        if ($Text -cnotmatch $pattern) { throw 'invalid JSON fields' }
    }
    $serializer = [System.Web.Script.Serialization.JavaScriptSerializer]::new()
    $serializer.MaxJsonLength = 1048576
    $serializer.RecursionLimit = 16
    $value = $serializer.DeserializeObject($Text)
    return ,$value
}

function ConvertFrom-ConsoleIsoTime {
    param($Value, [bool]$AllowNull = $false)
    if ($null -eq $Value) {
        if ($AllowNull) { return $null }
        throw 'invalid timestamp'
    }
    if ($Value -isnot [string]) { throw 'invalid timestamp' }
    if (-not [regex]::IsMatch($Value, '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,7})?(?:Z|[+-]\d{2}:?\d{2})$')) { throw 'invalid timestamp' }
    $dto = [DateTimeOffset]::MinValue
    if (-not [DateTimeOffset]::TryParse($Value, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::RoundtripKind, [ref]$dto)) { throw 'invalid timestamp' }
    return $dto
}

function ConvertTo-ConsoleCount {
    param($Value, [string]$Name = '数值')
    if ($null -eq $Value -or $Value -is [bool]) { throw ('invalid count: ' + $Name) }
    if (-not ($Value -is [int] -or $Value -is [long] -or $Value -is [int16] -or $Value -is [byte] -or $Value -is [sbyte] -or $Value -is [uint16] -or $Value -is [uint32])) { throw ('invalid count: ' + $Name) }
    $n = [long]$Value
    if ($n -lt 0) { throw ('negative count: ' + $Name) }
    return $n
}

function Assert-ConsoleExactKeys {
    param($Object, [string[]]$Keys)
    if ($Object -isnot [System.Collections.IDictionary]) { throw 'invalid object' }
    if ($Object.Count -ne $Keys.Count) { throw 'unexpected field count' }
    foreach ($key in $Keys) {
        if (-not (Test-ConsoleHasKey -Object $Object -Key $key)) { throw ('missing field: ' + $key) }
    }
}

function Test-ConsoleFingerprint {
    param($Value)
    return ($Value -is [string] -and $Value -cmatch '\A[0-9a-f]{64}\z')
}

function Get-ConsolePinPath {
    param([string]$Origin)
    $address = Test-ConsoleServerAddress -Address $Origin
    if (-not $address.Ok -or -not [IO.Path]::IsPathRooted($script:ConsolePinDirectory)) { throw 'invalid pin path' }
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $hash = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($address.Origin))
        $name = [BitConverter]::ToString($hash).Replace('-', '').ToLowerInvariant() + '.pin'
        return [IO.Path]::Combine($script:ConsolePinDirectory, $name)
    } finally { $sha.Dispose() }
}

function Read-ConsolePin {
    param([string]$Path)
    # 仅明确不存在时视为首次使用。权限、占用或格式错误均阻止登录。
    try { $stream = [IO.File]::OpenRead($Path) }
    catch [IO.FileNotFoundException] { return $null }
    catch [IO.DirectoryNotFoundException] {
        if ([IO.File]::Exists([IO.Path]::GetDirectoryName($Path))) { throw 'invalid binding directory' }
        return $null
    }
    try {
        if ($stream.Length -ne 64) { throw 'invalid pin length' }
        $bytes = New-Object byte[] 64
        if ($stream.Read($bytes, 0, 64) -ne 64) { throw 'incomplete pin' }
        $pin = [Text.Encoding]::ASCII.GetString($bytes)
        if (-not (Test-ConsoleFingerprint $pin)) { throw 'invalid pin' }
        return $pin
    } finally { $stream.Dispose() }
}

function Save-ConsolePin {
    param([string]$Origin, [string]$Fingerprint, $PreviousPin)
    if (-not (Test-ConsoleFingerprint $Fingerprint)) { throw 'invalid fingerprint' }
    $path = Get-ConsolePinPath $Origin
    $current = Read-ConsolePin $path
    if ($current -ceq $Fingerprint) { return }
    if ($current -cne $PreviousPin) { throw 'binding changed during login' }
    [void][IO.Directory]::CreateDirectory($script:ConsolePinDirectory)
    $temp = [IO.Path]::Combine($script:ConsolePinDirectory, [IO.Path]::GetRandomFileName())
    try {
        [IO.File]::WriteAllBytes($temp, [Text.Encoding]::ASCII.GetBytes($Fingerprint))
        if ($null -eq $current) { [IO.File]::Move($temp, $path) }
        else { [IO.File]::Replace($temp, $path, [System.Management.Automation.Language.NullString]::Value) }
    } finally { [IO.File]::Delete($temp) }
}

function Confirm-ConsoleInstanceChange {
    param($Ui)
    $message = '此服务器地址对应的数据实例与上次登录时不同，可能已更换数据库或连到了其他服务。请先向维护者确认。是否切换到新的数据实例？选择“否”将停止登录；选择“是”后，只有登录成功才会更新本机记录。'
    $answer = [System.Windows.Forms.MessageBox]::Show($Ui.Form, $message, '数据实例已变化',
        [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning,
        [System.Windows.Forms.MessageBoxDefaultButton]::Button2)
    return ($answer -eq [System.Windows.Forms.DialogResult]::Yes)
}

function Test-ConsoleInstanceEcho {
    param($EchoValues, [AllowNull()][AllowEmptyString()][string]$ExpectedInstance)
    if (-not (Test-ConsoleFingerprint $ExpectedInstance)) { return $false }
    if ($null -eq $EchoValues) { return $false }
    $list = @($EchoValues)
    if ($list.Count -ne 1) { return $false }
    $value = $list[0]
    if ($value -isnot [string]) { return $false }
    return [string]::Equals($value, $ExpectedInstance, [StringComparison]::Ordinal)
}

function Get-ConsoleDirectoryInfoVerdict {
    param($Object)
    $bad = {
        param([string]$Code, [string]$Message)
        return [pscustomobject]@{ Ok = $false; Code = $Code; Message = $Message }
    }
    if ($Object -isnot [System.Collections.IDictionary]) { return (& $bad 'wrong_shape' '服务身份响应格式异常（疑似不是高数 AI 学习服务或旧版本），已停止连接。') }
    $service = $Object['service']
    if ($service -isnot [string] -or -not [string]::Equals($service, $script:ConsoleServiceName, [StringComparison]::Ordinal)) {
        return (& $bad 'wrong_service' '目标服务不是高数 AI 学习服务（service 标识不匹配），已停止连接。')
    }
    $version = $Object['version']
    if ($version -is [bool] -or -not ($version -is [int] -or $version -is [long])) {
        return (& $bad 'wrong_version' '服务版本无法识别（需要整数接口版本 V1），已停止连接。')
    }
    if ([long]$version -ne [long]$script:ConsoleApiVersion) {
        return (& $bad 'wrong_version' '服务版本不兼容：本工具仅支持接口版本 V1，请确认服务器版本后重试。')
    }
    try { Assert-ConsoleExactKeys -Object $Object -Keys @('service', 'version') } catch {
        return (& $bad 'wrong_shape' '服务身份响应不是 V1 严格 JSON（可能不是高数 AI 学习服务），已停止连接。')
    }
    return [pscustomobject]@{ Ok = $true; Code = 'ok'; Message = '' }
}

function Test-ConsoleDirectoryInfo {
    param($Object)
    try {
        return [bool](Get-ConsoleDirectoryInfoVerdict -Object $Object).Ok
    } catch {
        return $false
    }
}

function ConvertFrom-ConsoleInstanceCheckPayload {
    param($Object)
    $bad = {
        param([string]$Code, [string]$Message)
        return [pscustomobject]@{ Ok = $false; Code = $Code; Message = $Message; Fingerprint = $null }
    }
    if ($Object -isnot [System.Collections.IDictionary]) { return (& $bad 'invalid_shape' '数据实例核验响应格式异常，已停止连接。') }
    $service = $Object['service']
    if ($service -isnot [string] -or -not [string]::Equals($service, $script:ConsoleServiceName, [StringComparison]::Ordinal)) { return (& $bad 'wrong_service' '数据实例核验响应不是高数 AI 学习服务，已停止连接。') }
    $version = $Object['version']
    if ($version -is [bool] -or -not ($version -is [int] -or $version -is [long]) -or [long]$version -ne [long]$script:ConsoleApiVersion) {
        return (& $bad 'wrong_version' '数据实例核验响应的接口版本不兼容，已停止连接。')
    }
    try { Assert-ConsoleExactKeys -Object $Object -Keys @('service', 'version', 'fingerprint') } catch {
        return (& $bad 'invalid_shape' '数据实例核验响应不是严格 JSON 格式，已停止连接。')
    }
    $fingerprint = $Object['fingerprint']
    if (-not (Test-ConsoleFingerprint $fingerprint)) {
        return (& $bad 'invalid_instance' '数据实例核验响应格式异常，已停止连接。')
    }
    return [pscustomobject]@{ Ok = $true; Code = 'ok'; Message = ''; Fingerprint = $fingerprint }
}

function ConvertFrom-ConsoleLoginPayload {
    param($Object, [Parameter(Mandatory)][string]$ExpectedUsername)
    Assert-ConsoleExactKeys -Object $Object -Keys @('token', 'expires_at', 'username', 'version')
    $token = $Object['token']
    if ($token -isnot [string] -or $token -cnotmatch '^[\x21-\x7E]{8,4096}\z') { throw 'invalid token' }
    $username = $Object['username']
    if ($username -isnot [string] -or -not [string]::Equals($username, $ExpectedUsername, [StringComparison]::Ordinal)) { throw 'username mismatch' }
    $version = $Object['version']
    if ($version -is [bool] -or -not ($version -is [int] -or $version -is [long]) -or [long]$version -ne [long]$script:ConsoleApiVersion) { throw 'version mismatch' }
    $expRaw = $Object['expires_at']
    $expiresAt = ConvertFrom-ConsoleIsoTime -Value $expRaw
    if ($expiresAt -le [DateTimeOffset]::UtcNow) { throw 'expired token' }
    return [pscustomobject]@{ Token = $token; Username = $username; ExpiresAt = $expiresAt; ExpiresAtRaw = $expRaw }
}

function ConvertFrom-ConsoleUsersPayload {
    param($Object, [Parameter(Mandatory)][int]$ExpectedPage, [Parameter(Mandatory)][int]$ExpectedPageSize)
    Assert-ConsoleExactKeys -Object $Object -Keys @('page', 'page_size', 'total', 'as_of', 'summary', 'items')
    $page = ConvertTo-ConsoleCount -Value $Object['page'] -Name 'page'
    $pageSize = ConvertTo-ConsoleCount -Value $Object['page_size'] -Name 'page_size'
    if ($page -ne $ExpectedPage -or $pageSize -ne $ExpectedPageSize) { throw 'page mismatch' }
    $total = ConvertTo-ConsoleCount -Value $Object['total'] -Name 'total'
    $asOfRaw = $Object['as_of']
    $asOf = ConvertFrom-ConsoleIsoTime -Value $asOfRaw
    $summaryObj = $Object['summary']
    Assert-ConsoleExactKeys -Object $summaryObj -Keys @('total', 'admins', 'ready', 'pending', 'expired', 'inactive', 'valid_sessions')
    $summary = @{
        total = ConvertTo-ConsoleCount -Value $summaryObj['total'] -Name 'summary.total'
        admins = ConvertTo-ConsoleCount -Value $summaryObj['admins'] -Name 'summary.admins'
        ready = ConvertTo-ConsoleCount -Value $summaryObj['ready'] -Name 'summary.ready'
        pending = ConvertTo-ConsoleCount -Value $summaryObj['pending'] -Name 'summary.pending'
        expired = ConvertTo-ConsoleCount -Value $summaryObj['expired'] -Name 'summary.expired'
        inactive = ConvertTo-ConsoleCount -Value $summaryObj['inactive'] -Name 'summary.inactive'
        valid_sessions = ConvertTo-ConsoleCount -Value $summaryObj['valid_sessions'] -Name 'summary.valid_sessions'
    }
    if ($summary.admins -gt $summary.total -or $summary.valid_sessions -gt $summary.total -or ($summary.ready + $summary.pending + $summary.expired + $summary.inactive) -ne $summary.total) { throw 'summary inconsistent' }
    $rawItems = $Object['items']
    if ($null -eq $rawItems -or $rawItems -is [string] -or $rawItems -isnot [System.Collections.IList]) { throw 'invalid items' }
    if ($rawItems.Count -gt $pageSize) { throw 'too many items' }
    $allowedKinds = @('admin', 'test', 'trial', 'paid', 'forever', 'free')
    $allowedAccess = @('ready', 'pending', 'expired', 'inactive')
    $itemKeys = @('id', 'username', 'kind', 'access', 'created_at', 'last_login_at', 'plan_expires_at', 'gate_required', 'survey_done', 'share_visits', 'share_required', 'has_session')
    $items = New-Object System.Collections.ArrayList
    foreach ($raw in $rawItems) {
        Assert-ConsoleExactKeys -Object $raw -Keys $itemKeys
        $id = ConvertTo-ConsoleCount -Value $raw['id'] -Name 'item.id'
        if ($id -le 0) { throw 'invalid id' }
        $username = $raw['username']
        if ($username -isnot [string] -or $username.Length -lt 1 -or $username.Length -gt 200 -or [string]::IsNullOrWhiteSpace($username) -or $username -match '[\x00-\x1F\x7F]') { throw 'invalid username' }
        $kind = $raw['kind']
        if ($kind -isnot [string] -or $allowedKinds -notcontains $kind) { throw 'invalid kind' }
        if ($allowedKinds.IndexOf($kind) -lt 0) { throw 'invalid kind' }
        $access = $raw['access']
        if ($access -isnot [string] -or $allowedAccess.IndexOf($access) -lt 0) { throw 'invalid access' }
        $createdRaw = $raw['created_at']
        $createdAt = ConvertFrom-ConsoleIsoTime -Value $createdRaw
        $lastRaw = $raw['last_login_at']
        $lastAt = ConvertFrom-ConsoleIsoTime -Value $lastRaw -AllowNull $true
        $planRaw = $raw['plan_expires_at']
        $planAt = ConvertFrom-ConsoleIsoTime -Value $planRaw -AllowNull $true
        foreach ($boolKey in @('gate_required', 'survey_done', 'has_session')) {
            if ($raw[$boolKey] -isnot [bool]) { throw ('invalid boolean: ' + $boolKey) }
        }
        $shareVisits = ConvertTo-ConsoleCount -Value $raw['share_visits'] -Name 'share_visits'
        $shareRequired = ConvertTo-ConsoleCount -Value $raw['share_required'] -Name 'share_required'
        [void]$items.Add(@{
            id = $id; username = $username; kind = $kind; access = $access;
            created_at_raw = $createdRaw; created_at = $createdAt;
            last_login_at_raw = $lastRaw; last_login_at = $lastAt;
            plan_expires_at_raw = $planRaw; plan_expires_at = $planAt;
            gate_required = [bool]$raw['gate_required']; survey_done = [bool]$raw['survey_done'];
            share_visits = $shareVisits; share_required = $shareRequired; has_session = [bool]$raw['has_session']
        })
    }
    return @{ Page = [int]$page; PageSize = [int]$pageSize; Total = $total; AsOfRaw = $asOfRaw; AsOf = $asOf; Summary = $summary; Items = $items.ToArray() }
}

function Format-ConsoleTime {
    param($Value, [switch]$Full)
    if ($null -eq $Value -or $Value -isnot [DateTimeOffset]) { return '—' }
    $off = $Value.Offset
    $sign = if ($off.TotalMinutes -lt 0) { '-' } else { '+' }
    $absMinutes = [int][Math]::Abs($off.TotalMinutes)
    $tz = '{0}{1:00}:{2:00}' -f $sign, [Math]::Floor($absMinutes / 60), ($absMinutes % 60)
    if ($Full) { return ($Value.ToString('yyyy-MM-dd HH:mm:ss', [System.Globalization.CultureInfo]::InvariantCulture) + ' UTC' + $tz) }
    return $Value.ToString('yyyy-MM-dd HH:mm', [System.Globalization.CultureInfo]::InvariantCulture)
}

function ConvertTo-ConsoleDisplayText {
    param([AllowNull()][AllowEmptyString()][string]$Text, [int]$MaxLength = 0)
    if ($null -eq $Text) { return '' }
    $value = [regex]::Replace($Text, '[\x00-\x1F\x7F\u2028\u2029]+', ' ')
    $value = $value.Trim()
    if ($MaxLength -gt 0 -and $value.Length -gt $MaxLength) { $value = $value.Substring(0, $MaxLength - 1) + '…' }
    return $value
}

function Get-ConsoleKindLabel {
    param([string]$Kind)
    switch ($Kind) {
        'admin' { return '管理员' }
        'test' { return '测试服（历史）' }
        'trial' { return '试用（历史）' }
        'paid' { return '付费（历史）' }
        'forever' { return '本体免费' }
        default { return '未开通（历史）' }
    }
}

function Get-ConsoleAccessLabel {
    param([string]$Access)
    switch ($Access) {
        'ready' { return '可使用' }
        'pending' { return '待问卷' }
        'expired' { return '已到期（历史）' }
        'inactive' { return '已停用' }
        default { return '未知' }
    }
}

function Get-ConsoleItemAccess {
    param($Item)
    if ($Item.kind -eq 'admin') { return 'ready' }
    return [string]$Item.access
}

function Get-ConsoleProgressText {
    param($Item)
    if ($Item.kind -eq 'admin' -or -not $Item.gate_required) { return '免做' }
    $survey = if ($Item.survey_done) { '问卷已完成' } else { '问卷未完成' }
    $share = '转发 {0}/{1}' -f $Item.share_visits, $Item.share_required

    return ('{0}｜{1}' -f $survey, $share)
}

function Get-ConsoleUsersPathAndQuery {
    param(
        [int]$Page = 1,
        [int]$PageSize = 50,
        [string]$Kind = 'all',
        [string]$Access = 'all',
        [string]$Session = 'all',
        [AllowNull()][AllowEmptyString()][string]$Query = ''
    )
    if ($Page -lt 1 -or $Page -gt 1000000) { throw 'invalid page' }
    if ($PageSize -lt 1 -or $PageSize -gt 100) { throw 'invalid page_size' }
    if ([Array]::IndexOf($script:ConsoleKindValues, $Kind) -lt 0) { throw 'invalid kind' }
    if ([Array]::IndexOf($script:ConsoleAccessValues, $Access) -lt 0) { throw 'invalid access' }
    if ([Array]::IndexOf($script:ConsoleSessionValues, $Session) -lt 0) { throw 'invalid session' }
    if ($null -eq $Query) { $Query = '' }
    if ($Query.Length -gt $script:ConsoleMaxQueryLength) { throw 'query too long' }
    $encoded = [Uri]::EscapeDataString($Query)
    return ('/api/admin-directory/users?page={0}&page_size={1}&kind={2}&access={3}&session={4}&q={5}' -f $Page, $PageSize, $Kind, $Access, $Session, $encoded)
}

function New-ConsoleSession {
    param(
        [Parameter(Mandatory)][string]$Origin,
        [Parameter(Mandatory)][string]$Token,
        [Parameter(Mandatory)][string]$Username,
        [Parameter(Mandatory)][DateTimeOffset]$ExpiresAt,
        [string]$ExpiresAtRaw = '',
        [AllowNull()][AllowEmptyString()][string]$Fingerprint = ''
    )
    if ([string]::IsNullOrEmpty($ExpiresAtRaw)) { $ExpiresAtRaw = $ExpiresAt.ToString('o', [System.Globalization.CultureInfo]::InvariantCulture) }
    if ($Fingerprint -and -not (Test-ConsoleFingerprint $Fingerprint)) { throw 'invalid fingerprint' }
    return @{ Origin = $Origin; Token = $Token; Username = $Username; ExpiresAt = $ExpiresAt; ExpiresAtRaw = $ExpiresAtRaw; Instance = $Fingerprint }
}

function Clear-ConsoleSession {
    param($Session)
    if ($Session -is [hashtable]) {
        foreach ($key in @('Token', 'Username', 'ExpiresAt', 'ExpiresAtRaw', 'Origin', 'Instance')) {
            if ($Session.ContainsKey($key)) { $Session[$key] = $null }
        }
    }
}

function New-ConsoleHttpClient {
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect = $false
    $handler.UseProxy = $false
    $handler.UseCookies = $false
    $handler.UseDefaultCredentials = $false
    $handler.Credentials = $null
    $handler.PreAuthenticate = $false
    $handler.AutomaticDecompression = [System.Net.DecompressionMethods]::None
    $handler.CheckCertificateRevocationList = $true
    $client = [System.Net.Http.HttpClient]::new($handler, $true)
    $client.Timeout = [System.Threading.Timeout]::InfiniteTimeSpan
    $client.MaxResponseContentBufferSize = [int64](1048576)
    $client.DefaultRequestHeaders.Clear()
    return $client
}

function Get-ConsoleHttpStatusMessage {
    param([int]$StatusCode, [string]$Kind)
    if ($StatusCode -ge 300 -and $StatusCode -lt 400) { return ('服务器返回了重定向（HTTP {0}），为保护凭据已停止访问。' -f $StatusCode) }
    if ($StatusCode -eq 404) {
        if ($Kind -eq 'Check') { return '服务器不支持数据实例核验接口（HTTP 404）：可能是旧版本或其他服务。' }
        if ($Kind -eq 'Info' -or $Kind -eq 'Login' -or $Kind -eq 'Users') { return '服务器未提供所需的管理接口（HTTP 404）：可能是旧版本或不是高数 AI 学习服务。' }
        return '服务器暂时无法完成请求（HTTP 404），请稍后重试。'
    }
    if ($StatusCode -eq 409) {
        if ($Kind -in @('Check', 'Login', 'Users')) { return '数据实例已变化或无法确认（HTTP 409），请重新测试连接。' }
        return '服务器状态冲突（HTTP 409），请重新测试连接后重试。'
    }
    if ($StatusCode -eq 503) {
        if ($Kind -eq 'Check' -or $Kind -eq 'Login' -or $Kind -eq 'Users') { return '服务端数据实例校验暂不可用（HTTP 503）：主机实例标记缺失、与数据库不一致或服务暂不可用，请稍后重新测试连接。' }
        return '服务器暂时不可用（HTTP 503），请稍后重试。'
    }
    if ($StatusCode -eq 401) {
        if ($Kind -eq 'Login') { return '账号不可用：用户名或密码不正确，或该专用管理员账号未获授权/已停用。' }
        if ($Kind -eq 'Logout') { return '退出登录请求未被服务器接受。' }
        return '管理员身份已失效，请重新测试连接并登录。'
    }
    if ($StatusCode -eq 403) {
        if ($Kind -eq 'Info' -or $Kind -eq 'Check' -or $Kind -eq 'Login' -or $Kind -eq 'Users') { return '服务器拒绝访问（HTTP 403），请检查是否使用受信任的 HTTPS 根地址。' }
        return '服务器拒绝访问（HTTP 403），请稍后重试。'
    }
    if ($StatusCode -eq 429) {
        if ($Kind -eq 'Login') { return '尝试次数过多，请稍后重试。' }
        if ($Kind -eq 'Users') { return '查询过于频繁，请稍后重试。' }
        return '操作过于频繁，请稍后重试。'
    }
    if ($StatusCode -eq 422) {
        if ($Kind -eq 'Users') { return '查询条件无效，请调整筛选条件后重试。' }
        if ($Kind -eq 'Login') { return '登录请求无效，请检查输入后重试。' }
        return '请求参数无效，请检查后重试。'
    }
    if ($Kind -eq 'Info' -or $Kind -eq 'Check') { return '该地址不是可确认的高数 AI 学习服务，请检查地址后重试。' }
    if ($StatusCode -ge 500) { return '服务器暂时不可用，请稍后重试。' }
    return ('服务器暂时无法完成请求（HTTP {0}），请稍后重试。' -f $StatusCode)
}

function ConvertTo-ConsoleExchangeError {
    param($Exception, $Operation)
    $cancelled = $false
    $isTls = $false
    $isIo = $false
    $probe = $Exception
    while ($null -ne $probe) {
        if ($probe -is [System.OperationCanceledException] -or $probe -is [System.Threading.Tasks.TaskCanceledException]) { $cancelled = $true }
        if ($probe -is [System.Security.Authentication.AuthenticationException]) { $isTls = $true }
        if ($probe -is [System.Net.WebException]) {
            $st = $probe.Status
            if ($st -eq [System.Net.WebExceptionStatus]::TrustFailure -or $st -eq [System.Net.WebExceptionStatus]::SecureChannelFailure) { $isTls = $true }
        }
        if ($probe -is [System.IO.IOException]) { $isIo = $true }
        $probe = $probe.InnerException
    }
    if ($cancelled) {
        switch ($Operation.Kind) {
            'Info' { $msg = '测试连接超时，请检查服务器地址和网络后重试。' }
            'Check' { $msg = '数据实例核验超时，请检查服务器地址和网络后重试。' }
            'Login' { $msg = '登录请求超时，请稍后重试。' }
            'Users' { $msg = '查询超时，请稍后重试。' }
            'Logout' { $msg = '退出请求超时。' }
            default { $msg = '请求超时，请稍后重试。' }
        }
        return @{ Ok = $false; StatusCode = $null; ErrorCode = 'timeout'; Message = $msg; Text = $null }
    }
    if ($isTls) { return @{ Ok = $false; StatusCode = $null; ErrorCode = 'tls'; Message = 'TLS/证书校验失败：无法建立受信任的安全连接，请检查服务器证书和地址。'; Text = $null } }
    if ($isIo) { return @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '网络连接中断：与服务器的连接已断开，请稍后重试。'; Text = $null } }
    return @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '网络连接失败：无法连接学习服务器，请检查地址和网络后重试。'; Text = $null }
}

function Get-ConsoleOwnerActiveOperation {
    param($Owner)
    if ($null -eq $Owner -or $Owner -isnot [hashtable]) { return $null }
    if ($Owner.ContainsKey('State') -and $Owner.State -is [hashtable] -and $Owner.State.ContainsKey('ActiveOperation')) { return $Owner.State.ActiveOperation }
    if ($Owner.ContainsKey('ActiveOperation')) { return $Owner.ActiveOperation }
    return $null
}

function Set-ConsoleOwnerActiveOperation {
    param($Owner, $Operation)
    if ($null -eq $Owner -or $Owner -isnot [hashtable]) { return }
    if ($Owner.ContainsKey('State') -and $Owner.State -is [hashtable] -and $Owner.State.ContainsKey('ActiveOperation')) { $Owner.State.ActiveOperation = $Operation; return }
    if ($Owner.ContainsKey('ActiveOperation')) { $Owner.ActiveOperation = $Operation }
}

function Clear-ConsoleOwnerActiveOperation {
    param($Owner, $Operation)
    if ($null -eq $Owner -or $Owner -isnot [hashtable] -or $null -eq $Operation) { return }
    if ($Owner.ContainsKey('State') -and $Owner.State -is [hashtable] -and $Owner.State.ContainsKey('ActiveOperation')) {
        if ([object]::ReferenceEquals($Owner.State.ActiveOperation, $Operation)) { $Owner.State.ActiveOperation = $null }
        return
    }
    if ($Owner.ContainsKey('ActiveOperation')) {
        if ([object]::ReferenceEquals($Owner.ActiveOperation, $Operation)) { $Owner.ActiveOperation = $null }
    }
}

function Complete-ConsoleOperation {
    param([Parameter(Mandatory)]$Operation, [Parameter(Mandatory)]$Result)
    $op = $Operation
    if ($op.Completed) { return }
    $op.Completed = $true
    if ($null -ne $op.Timer) { try { $op.Timer.Stop() } catch { } }
    $owner = $op.Owner
    $callback = $op.OnComplete
    $op.Result = $Result
    try { if ($null -ne $op.Stream) { $op.Stream.Dispose() } } catch { }
    try { if ($null -ne $op.Response) { $op.Response.Dispose() } } catch { }
    try { if ($null -ne $op.Request) { $op.Request.Dispose() } } catch { }
    try { if ($null -ne $op.Cts) { $op.Cts.Cancel(); $op.Cts.Dispose() } } catch { }
    try { if ($null -ne $op.Client) { $op.Client.Dispose() } } catch { }
    try { if ($null -ne $op.Memory) { $op.Memory.Dispose() } } catch { }
    try { if ($null -ne $op.Timer) { $op.Timer.Dispose() } } catch { }
    $op.Stream = $null; $op.Response = $null; $op.Request = $null; $op.Cts = $null; $op.Client = $null
    $op.SendTask = $null; $op.StreamTask = $null; $op.ReadTask = $null; $op.Buffer = $null; $op.Memory = $null; $op.Timer = $null
    $op.BearerToken = $null; $op.Body = $null; $op.Fingerprint = $null; $op.ResponseInstanceValues = $null
    Clear-ConsoleOwnerActiveOperation -Owner $owner -Operation $op
    if ($null -ne $callback) {
        try { & $callback $op } catch {
            if ($null -ne $owner -and $owner.State -is [hashtable]) { $owner.State.Busy = $false; $owner.State.Loading = $false }
        }
    }
    $op.Context = $null
    $op.Owner = $null
}

function Stop-ConsoleOperation {
    param($Operation)
    if ($null -eq $Operation -or $Operation.Completed) { return }
    $op = $Operation
    $op.Cancelled = $true
    $op.Completed = $true
    $op.Context = $null
    try { if ($null -ne $op.Timer) { $op.Timer.Stop() } } catch { }
    try { if ($null -ne $op.Cts) { $op.Cts.Cancel() } } catch { }
    try { if ($null -ne $op.Stream) { $op.Stream.Dispose() } } catch { }
    try { if ($null -ne $op.Response) { $op.Response.Dispose() } } catch { }
    try { if ($null -ne $op.Request) { $op.Request.Dispose() } } catch { }
    try { if ($null -ne $op.Client) { $op.Client.Dispose() } } catch { }
    try { if ($null -ne $op.Cts) { $op.Cts.Dispose() } } catch { }
    try { if ($null -ne $op.Memory) { $op.Memory.Dispose() } } catch { }
    try { if ($null -ne $op.Timer) { $op.Timer.Dispose() } } catch { }
    $owner = $op.Owner
    $op.Owner = $null; $op.OnComplete = $null; $op.BearerToken = $null; $op.Body = $null; $op.Fingerprint = $null; $op.ResponseInstanceValues = $null
    $op.Timer = $null; $op.Client = $null; $op.Cts = $null; $op.Request = $null; $op.Response = $null; $op.Stream = $null; $op.Memory = $null
    Clear-ConsoleOwnerActiveOperation -Owner $owner -Operation $op
}

function Invoke-ConsoleOperationTick {
    param([Parameter(Mandatory)]$Operation)
    $op = $Operation
    if ($null -eq $op -or $op.Completed -or $op.Cancelled) { return }
    if ($op.Kind -eq 'Control' -and $op.Cts.IsCancellationRequested) {
        Complete-ConsoleOperation $op @{ Ok = $false; ErrorCode = 'timeout' }
        return
    }
    $result = $null
    try {
        if ($op.Phase -eq 'Sending') {
            if (-not $op.SendTask.IsCompleted) { return }
            $response = $op.SendTask.GetAwaiter().GetResult()
            $op.Response = $response
            $echoValues = @()
            if (-not $response.Headers.Contains('X-Gaoshu-Instance')) {
                try { $echoValues = @($response.Headers.GetValues($script:ConsoleInstanceHeader)) } catch { $echoValues = @() }
            }
            $op.ResponseInstanceValues = $echoValues
            $status = [int]$response.StatusCode
            if ($status -ne 200 -and -not ($op.Kind -eq 'Control' -and $status -eq 409)) {
                $message = Get-ConsoleHttpStatusMessage -StatusCode $status -Kind $op.Kind
                $result = @{ Ok = $false; StatusCode = $status; ErrorCode = 'http'; Message = $message; Text = $null; EchoValues = @($op.ResponseInstanceValues) }
            } else {
                $contentLength = $response.Content.Headers.ContentLength
                if ($null -ne $contentLength -and [long]$contentLength -gt $op.MaxBytes) {
                    $result = @{ Ok = $false; StatusCode = 200; ErrorCode = 'too_large'; Message = '服务器返回内容过大，已停止读取。'; Text = $null; EchoValues = @($op.ResponseInstanceValues) }
                } else {
                    $op.Phase = 'Opening'
                    $op.StreamTask = $op.Response.Content.ReadAsStreamAsync()
                    return
                }
            }
        } elseif ($op.Phase -eq 'Opening') {
            if (-not $op.StreamTask.IsCompleted) { return }
            $op.Stream = $op.StreamTask.GetAwaiter().GetResult()
            $op.Buffer = New-Object byte[] 16384
            $op.Memory = [System.IO.MemoryStream]::new()
            $op.Phase = 'Reading'
            $op.ReadTask = $op.Stream.ReadAsync($op.Buffer, 0, $op.Buffer.Length, $op.Cts.Token)
            return
        } elseif ($op.Phase -eq 'Reading') {
            if (-not $op.ReadTask.IsCompleted) { return }
            $read = [int]$op.ReadTask.GetAwaiter().GetResult()
            if ($read -eq 0) {
                $bytes = $op.Memory.ToArray()
                $text = [System.Text.UTF8Encoding]::new($false, $true).GetString($bytes)
                $result = @{ Ok = $true; StatusCode = 200; ErrorCode = $null; Message = $null; Bytes = $bytes; Text = $text; EchoValues = @($op.ResponseInstanceValues) }
                if ($op.Kind -eq 'Control' -and [int]$op.Response.StatusCode -eq 409) {
                    $result = @{ Ok = $false; StatusCode = 409; ErrorCode = 'http'; Text = $null }
                    try {
                        $code = (ConvertFrom-ConsoleJsonText $text)['detail']['code']
                        if ($code -is [string] -and $code -cin @('duplicate_username','stale_version','invalid_state','idempotency_conflict')) { $result.ErrorCode = $code }
                    } catch { }
                }
            } else {
                $op.Memory.Write($op.Buffer, 0, $read)
                if ($op.Memory.Length -gt $op.MaxBytes) {
                    $result = @{ Ok = $false; StatusCode = 200; ErrorCode = 'too_large'; Message = '服务器返回内容过大，已停止读取。'; Text = $null; EchoValues = @($op.ResponseInstanceValues) }
                } else {
                    $op.ReadTask = $op.Stream.ReadAsync($op.Buffer, 0, $op.Buffer.Length, $op.Cts.Token)
                    return
                }
            }
        }
    } catch {
        if ($op.Cancelled -or $op.Completed) { return }
        $result = ConvertTo-ConsoleExchangeError -Exception $_.Exception -Operation $op
        $result.EchoValues = @()
    }
    if ($null -ne $result) { Complete-ConsoleOperation -Operation $op -Result $result }
}

function Start-ConsoleExchange {
    param(
        $Owner = $null,
        [Parameter(Mandatory)][ValidateSet('GET', 'POST')][string]$Method,
        [Parameter(Mandatory)][string]$Origin,
        [Parameter(Mandatory)][string]$PathAndQuery,
        [AllowNull()][string]$Body = $null,
        [AllowNull()][string]$BearerToken = $null,
        [Parameter(Mandatory)][ValidateSet('Info', 'Check', 'Login', 'Users', 'Logout', 'Control')][string]$Kind,
        [int]$TimeoutMs = 10000,
        [int]$MaxBytes = 524288,
        $Context = $null,
        $OnComplete = $null,
        [AllowNull()][AllowEmptyString()][string]$Fingerprint = ''
    )
    $addr = Test-ConsoleServerAddress -Address $Origin
    if (-not $addr.Ok -or $addr.Origin -cne $Origin) { throw 'invalid server origin' }
    if ($null -eq $PathAndQuery -or $PathAndQuery -notmatch '^/(api/admin-directory|api/study-link/v1|api/admin-control/v1)/' -or $PathAndQuery -match '[\x00-\x20\x7F#]') { throw 'invalid endpoint' }
    $hasToken = -not [string]::IsNullOrEmpty($BearerToken)
    $hasInstance = -not [string]::IsNullOrEmpty($Fingerprint)
    if ($hasInstance -and -not (Test-ConsoleFingerprint $Fingerprint)) { throw 'invalid fingerprint' }
    if ($Kind -eq 'Control') {
        if (-not $hasInstance -or $PathAndQuery -cnotmatch '\A/api/admin-control/v1/(info|login|logout|actions|users/[1-9][0-9]*|trash\?page=[1-9][0-9]*)\z') { throw 'invalid control request' }
        $endpoint = $Matches[1]
        $post = $endpoint -in @('login', 'logout', 'actions')
        $json = $endpoint -in @('login', 'actions')
        if (($Method -eq 'POST') -ne $post -or $hasToken -ne ($endpoint -notin @('login','info')) -or $json -eq [string]::IsNullOrEmpty($Body)) { throw 'invalid control credentials' }
    } elseif ($Kind -eq 'Info') {
        if ($Method -ne 'GET' -or $PathAndQuery -ne '/api/admin-directory/info' -or $hasToken -or $hasInstance -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid info request' }
    } elseif ($Kind -eq 'Check') {
        if ($Method -ne 'GET' -or $PathAndQuery -ne $script:ConsoleLinkCheckPath -or $hasToken -or $hasInstance -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid check request' }
    } elseif ($Kind -eq 'Login') {
        if ($Method -ne 'POST' -or $PathAndQuery -ne '/api/admin-directory/login' -or $hasToken -or -not $hasInstance -or [string]::IsNullOrEmpty($Body)) { throw 'invalid login request' }
    } elseif ($Kind -eq 'Logout') {
        if ($Method -ne 'POST' -or $PathAndQuery -ne '/api/admin-directory/logout' -or -not $hasToken -or $hasInstance -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid logout request' }
    } elseif ($Kind -eq 'Users') {
        if ($Method -ne 'GET' -or $PathAndQuery -notmatch '^/api/admin-directory/users\?' -or -not $hasToken -or -not $hasInstance -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid users request' }
    }
    if ($hasToken -and $BearerToken -cnotmatch '^[\x21-\x7E]{8,4096}$') { throw 'invalid bearer token' }
    $TimeoutMs = [Math]::Max(500, [Math]::Min(15000, $TimeoutMs))
    $MaxBytes = [Math]::Max(256, [Math]::Min(524288, $MaxBytes))
    $existingOperation = Get-ConsoleOwnerActiveOperation -Owner $Owner
    if ($null -ne $existingOperation) { Stop-ConsoleOperation -Operation $existingOperation }
    Set-ConsoleOwnerActiveOperation -Owner $Owner -Operation $null
    $client = $null; $cts = $null; $request = $null
    try {
        $client = New-ConsoleHttpClient
        $uri = [Uri]::new($Origin + $PathAndQuery, [UriKind]::Absolute)
        $request = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::new($Method), $uri)
        if (-not [string]::IsNullOrEmpty($Body)) { $request.Content = [System.Net.Http.StringContent]::new([string]$Body, [System.Text.Encoding]::UTF8, 'application/json') }
        if ($hasToken) { $request.Headers.Authorization = [System.Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer', $BearerToken) }
        if ($hasInstance) {
            if (-not $request.Headers.TryAddWithoutValidation($script:ConsoleInstanceHeader, $Fingerprint)) { throw 'invalid instance header' }
        }
        [void]$request.Headers.Accept.ParseAdd('application/json')
        $request.Headers.CacheControl = [System.Net.Http.Headers.CacheControlHeaderValue]::Parse('no-store')
        [void]$request.Headers.UserAgent.ParseAdd('GaoshuAdminOnline/1.0')
        $request.Version = [Version]'1.1'
        $cts = [System.Threading.CancellationTokenSource]::new()
        $cts.CancelAfter($TimeoutMs)
        $op = @{
            Owner = $Owner; Kind = $Kind; Origin = $Origin; Method = $Method; PathAndQuery = $PathAndQuery; Body = $Body; BearerToken = $BearerToken; Fingerprint = $Fingerprint; ResponseInstanceValues = $null;
            TimeoutMs = $TimeoutMs; MaxBytes = $MaxBytes; Context = $Context; OnComplete = $OnComplete;
            Client = $client; Cts = $cts; Request = $request; Response = $null; SendTask = $null; StreamTask = $null; ReadTask = $null;
            Stream = $null; Buffer = $null; Memory = $null; Phase = 'Sending'; Cancelled = $false; Timer = $null; Result = $null; Completed = $false
        }
        $op.SendTask = $client.SendAsync($request, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead, $cts.Token)
        $timer = [System.Windows.Forms.Timer]::new()
        $timer.Interval = 15
        $timer.Tag = $op
        $timer.Add_Tick({ param($sender, $eventArgs) Invoke-ConsoleOperationTick -Operation $sender.Tag })
        $op.Timer = $timer
        $timer.Start()
        Set-ConsoleOwnerActiveOperation -Owner $Owner -Operation $op
        return $op
    } catch {
        try { if ($null -ne $request) { $request.Dispose() } } catch { }
        try { if ($null -ne $cts) { $cts.Cancel(); $cts.Dispose() } } catch { }
        try { if ($null -ne $client) { $client.Dispose() } } catch { }
        $result = @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '网络连接失败：无法连接学习服务器，请检查地址和网络后重试。'; Text = $null; EchoValues = @() }
        if ($null -ne $OnComplete) {
            $fake = @{ Owner = $Owner; Kind = $Kind; Result = $result; Completed = $true; Cancelled = $false; Context = $Context; Origin = $Origin }
            try { & $OnComplete $fake } catch { }
        }
        return $null
    }
}

function Set-ConsoleLoginStatus {
    param([Parameter(Mandatory)]$Ui, [string]$Text, [ValidateSet('Info', 'Success', 'Error')][string]$Tone = 'Info')
    $pal = $script:ConsolePalette
    $color = switch ($Tone) { 'Success' { $pal.TealDark } 'Error' { $pal.Error } default { $pal.Muted } }
    $Ui.Controls.StatusLabel.Text = $Text
    $Ui.Controls.StatusLabel.ForeColor = Get-ConsoleColor $color
    try { $Ui.Controls.StatusLabel.Parent.PerformLayout() } catch { }
}

function Set-ConsoleLoginBadge {
    param([Parameter(Mandatory)]$Ui, [string]$Text, [ValidateSet('Info', 'Success', 'Error')][string]$Tone = 'Info')
    $pal = $script:ConsolePalette
    $color = switch ($Tone) { 'Success' { $pal.TealDark } 'Error' { $pal.Error } default { $pal.Muted } }
    $Ui.Controls.VerifyBadge.Text = $Text
    $Ui.Controls.VerifyBadge.ForeColor = Get-ConsoleColor $color
}

function Get-ConsoleExchangeFailureBadge {
    param($Result, [string]$Kind)
    if ($null -eq $Result) { return '请求失败' }
    if ($Result.ErrorCode -eq 'http') {
        $st = [int]$Result.StatusCode
        if ($st -ge 300 -and $st -lt 400) { return '服务器返回重定向' }
        if ($st -eq 401) {
            if ($Kind -eq 'Login') { return '账号不可用' }
            if ($Kind -eq 'Users') { return '登录状态失效' }
            return '登录请求未被接受'
        }
        if ($st -eq 404) {
            if ($Kind -eq 'Check') { return '服务器不支持实例核验' }
            return '服务接口不存在'
        }
        if ($st -eq 409) {
            if ($Kind -eq 'Check' -or $Kind -eq 'Login' -or $Kind -eq 'Users') { return '实例不匹配' }
            return '服务器状态冲突'
        }
        if ($st -eq 503) {
            if ($Kind -eq 'Check' -or $Kind -eq 'Login' -or $Kind -eq 'Users') { return '实例校验暂不可用' }
            return '服务暂不可用'
        }
        if ($st -eq 403) { return '服务器拒绝访问' }
        if ($st -eq 429) { return '尝试次数过多' }
        if ($st -ge 500) { return '服务暂不可用' }
        return ('请求失败（HTTP {0}）' -f $st)
    }
    switch ([string]$Result.ErrorCode) {
        'tls' { return 'TLS/证书校验失败' }
        'timeout' { if ($Kind -eq 'Check') { return '实例核验超时' } if ($Kind -eq 'Login') { return '登录超时' } return '连接超时' }
        'network' { return '网络连接失败' }
        'too_large' { return '响应内容过大' }
        default { return '请求失败' }
    }
}

function Get-ConsoleVerdictBadge {
    param([string]$Kind, [string]$Code)
    if ($Code -eq 'wrong_service') { return '不是高数 AI 学习服务' }
    if ($Code -eq 'wrong_version') { return '服务版本不兼容' }
    if ($Kind -eq 'Check') { return '实例核验响应异常' }
    return '服务身份响应异常'
}

function Set-ConsoleLoginVerificationFailed {
    param([Parameter(Mandatory)]$Ui, [string]$Badge, [string]$Message)
    $s = $Ui.State; $c = $Ui.Controls
    $s.Verified = $false; $s.Origin = $null
    $s.Instance = $null; $s.PreviousPin = $null
    $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
    Set-ConsoleLoginBadge -Ui $Ui -Text $Badge -Tone Error
    Set-ConsoleLoginStatus -Ui $Ui -Text $Message -Tone Error
    Update-ConsoleLoginUi -Ui $Ui
}

function Update-ConsoleLoginUi {
    param([Parameter(Mandatory)]$Ui)
    $pal = $script:ConsolePalette
    $c = $Ui.Controls
    $s = $Ui.State
    $busy = [bool]$s.Busy
    $verified = [bool]$s.Verified
    $c.AddressBox.ReadOnly = $verified -or $busy
    $c.TestButton.Visible = -not $verified
    $c.ChangeAddressButton.Visible = $verified
    Set-ConsoleButtonState -Button $c.TestButton -Enabled (-not $busy) -Style Secondary
    $c.TestButton.Text = if ($busy -and -not $verified) { '正在测试…' } else { '测试连接' }
    Set-ConsoleButtonState -Button $c.ChangeAddressButton -Enabled (-not $busy) -Style Secondary
    $fieldsEnabled = $verified -and (-not $busy)
    $c.UsernameBox.Enabled = $fieldsEnabled
    $c.PasswordBox.Enabled = $fieldsEnabled
    $fieldBg = if ($fieldsEnabled) { $pal.Surface } else { '#F3F7FA' }
    $c.UsernameBox.BackColor = Get-ConsoleColor $fieldBg
    $c.PasswordBox.BackColor = Get-ConsoleColor $fieldBg
    $canLogin = $fieldsEnabled -and $c.UsernameBox.Text.Length -gt 0 -and $c.PasswordBox.Text.Length -gt 0
    Set-ConsoleButtonState -Button $c.LoginButton -Enabled $canLogin -Style Primary
    $c.LoginButton.Text = if ($busy -and $verified) { '正在登录…' } else { '登录并查询' }
    if ($canLogin) { $Ui.Form.AcceptButton = $c.LoginButton } else { $Ui.Form.AcceptButton = $null }
    try { $c.AddressBox.Parent.PerformLayout() } catch { }
}

function Invoke-ConsoleLoginTestConnection {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    $c = $Ui.Controls
    if ($s.Busy) { return }
    $s.Instance = $null; $s.PreviousPin = $null
    $check = Test-ConsoleServerAddress -Address $c.AddressBox.Text
    if (-not $check.Ok) {
        $s.Verified = $false; $s.Origin = $null; $s.Address = $c.AddressBox.Text.Trim()
        $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
        Set-ConsoleLoginBadge -Ui $Ui -Text '地址未通过校验' -Tone Error
        Set-ConsoleLoginStatus -Ui $Ui -Text $check.Message -Tone Error
        Update-ConsoleLoginUi -Ui $Ui
        return
    }
    $s.Verified = $false; $s.Origin = $null; $s.Address = $check.Origin
    $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
    $c.AddressBox.Text = $check.Origin
    $s.Busy = $true
    Set-ConsoleLoginBadge -Ui $Ui -Text '正在核对服务器身份…' -Tone Info
    Set-ConsoleLoginStatus -Ui $Ui -Text '正在连接并核对高数 AI 学习服务身份与接口版本，请稍候…' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    [void](Start-ConsoleExchange -Owner $Ui -Method 'GET' -Origin $check.Origin -PathAndQuery '/api/admin-directory/info' -Kind 'Info' -TimeoutMs 8000 -MaxBytes 8192 -Context @{ Origin = $check.Origin } -OnComplete { param($op) Complete-ConsoleLoginTestConnection -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleLoginTestConnection {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Authenticated) { return }
    $origin = [string]$Operation.Context.Origin
    if ($Operation.Result.Ok) {
        $verdict = $null
        try {
            $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text -FlatFields 2
            $verdict = Get-ConsoleDirectoryInfoVerdict -Object $obj
        } catch {
            $verdict = [pscustomobject]@{ Ok = $false; Code = 'wrong_shape'; Message = '服务身份响应格式异常（疑似不是高数 AI 学习服务或旧版本），已停止连接。' }
        }
        if ($verdict.Ok -and $origin.Length -gt 0) {
            $s.Busy = $true
            $s.Verified = $false
            Set-ConsoleLoginBadge -Ui $Ui -Text '正在核对数据实例…' -Tone Info
            Set-ConsoleLoginStatus -Ui $Ui -Text '服务身份与接口版本已确认，正在核对数据实例，请稍候…' -Tone Info
            Update-ConsoleLoginUi -Ui $Ui
            [void](Start-ConsoleExchange -Owner $Ui -Method 'GET' -Origin $origin -PathAndQuery $script:ConsoleLinkCheckPath -Kind 'Check' -TimeoutMs 8000 -MaxBytes 8192 -Context @{ Origin = $origin } -OnComplete { param($op) Complete-ConsoleLoginInstanceCheck -Ui $op.Owner -Operation $op })
            return
        }
        if ($verdict.Ok) {
            $verdict = [pscustomobject]@{ Ok = $false; Code = 'wrong_shape'; Message = '测试连接上下文无效，请重新填写服务器地址后重试。' }
        }
        $s.Busy = $false
        Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge (Get-ConsoleVerdictBadge -Kind 'Info' -Code ([string]$verdict.Code)) -Message ([string]$verdict.Message)
        return
    }
    $s.Busy = $false
    $res = $Operation.Result
    $msg = if ($res.Message) { [string]$res.Message } else { '服务身份核对失败，请稍后重试。' }
    Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge (Get-ConsoleExchangeFailureBadge -Result $res -Kind 'Info') -Message $msg
}

function Complete-ConsoleLoginInstanceCheck {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Authenticated) { return }
    $s.Busy = $false
    $origin = [string]$Operation.Context.Origin
    $ok = $false; $payload = $null
    $failCode = 'invalid_shape'; $failMsg = '数据实例核验响应异常，已停止连接。'
    if ($Operation.Result.Ok) {
        try {
            $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text -FlatFields 3
            $payload = ConvertFrom-ConsoleInstanceCheckPayload -Object $obj
            if ($payload.Ok) { $ok = $true } else { $failCode = [string]$payload.Code; $failMsg = [string]$payload.Message }
        } catch {
            $ok = $false
            $failCode = 'invalid_shape'
            $failMsg = '数据实例核验响应格式异常，已停止连接。'
        }
    }
    if ($ok) {
        try {
            $previous = Read-ConsolePin (Get-ConsolePinPath $origin)
            if ($previous -and $previous -cne $payload.Fingerprint -and -not (Confirm-ConsoleInstanceChange -Ui $Ui)) {
                Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge '已取消切换' -Message '已停止登录，保留原有绑定。请确认服务器地址后重新测试连接。'
                return
            }
        } catch {
            Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge '无法核对本机记录' -Message '本机绑定记录损坏或无法读取。请联系维护者检查后再试。'
            return
        }
        $s.PreviousPin = $previous
        $s.Verified = $true
        $s.Origin = $origin
        $s.Address = $origin
        $s.Instance = $payload.Fingerprint
        $c.AddressBox.Text = $origin
        Set-ConsoleLoginBadge -Ui $Ui -Text '数据实例已核验' -Tone Success
        Set-ConsoleLoginStatus -Ui $Ui -Text '服务与数据实例已核验。请手动输入专用管理员用户名和密码。' -Tone Success
        Update-ConsoleLoginUi -Ui $Ui
        try { [void]$c.UsernameBox.Focus() } catch { }
        return
    }
    $badge = '数据实例核验未通过'; $msg = $failMsg
    if (-not $Operation.Result.Ok) {
        $res = $Operation.Result
        $msg = if ($res.Message) { [string]$res.Message } else { '数据实例核验失败，请稍后重试。' }
        $badge = Get-ConsoleExchangeFailureBadge -Result $res -Kind 'Check'
    } else {
        $badge = Get-ConsoleVerdictBadge -Kind 'Check' -Code $failCode
    }
    Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge $badge -Message $msg
}

function Invoke-ConsoleLoginChangeAddress {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Busy) { return }
    $s.Verified = $false; $s.Origin = $null
    $s.Instance = $null; $s.PreviousPin = $null
    $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
    Set-ConsoleLoginBadge -Ui $Ui -Text '尚未验证服务器' -Tone Info
    Set-ConsoleLoginStatus -Ui $Ui -Text '请修改服务器地址，然后重新测试连接（需重新核对服务与数据实例）。' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    try { [void]$c.AddressBox.Focus(); $c.AddressBox.SelectAll() } catch { }
}

function Invoke-ConsoleLoginSubmit {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Busy) { return }
    if (-not $s.Verified -or [string]::IsNullOrEmpty($s.Origin) -or -not (Test-ConsoleFingerprint $s.Instance)) {
        Set-ConsoleLoginStatus -Ui $Ui -Text '请先填写服务器地址并测试连接，核验通过后再登录。' -Tone Error
        Update-ConsoleLoginUi -Ui $Ui
        return
    }
    $username = $c.UsernameBox.Text.Trim()
    $password = $c.PasswordBox.Text
    if ($username.Length -eq 0 -or $password.Length -eq 0) {
        Set-ConsoleLoginStatus -Ui $Ui -Text '请输入专用管理员用户名和密码。' -Tone Error
        Update-ConsoleLoginUi -Ui $Ui
        return
    }
    $body = $null
    try { $body = (@{ username = $username; password = $password } | ConvertTo-Json -Compress) } catch {
        Set-ConsoleLoginStatus -Ui $Ui -Text '登录输入无法提交，请检查后重试。' -Tone Error
        return
    }
    $origin = $s.Origin
    $instance = [string]$s.Instance
    $s.Busy = $true
    Set-ConsoleLoginStatus -Ui $Ui -Text '正在核对专用管理员身份…' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    [void](Start-ConsoleExchange -Owner $Ui -Method 'POST' -Origin $origin -PathAndQuery '/api/admin-directory/login' -Body $body -Fingerprint $instance -Kind 'Login' -TimeoutMs 10000 -MaxBytes 8192 -Context ([pscustomobject]@{ Origin = $origin; Username = $username; Instance = $instance; PreviousPin = $s.PreviousPin }) -OnComplete { param($op) Complete-ConsoleLoginSubmit -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleLoginSubmit {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    $s.Busy = $false
    $context = $Operation.Context
    $success = $false; $session = $null
    $origin = ''; $username = ''; $instance = ''
    if ($null -ne $context) {
        if ($null -ne $context.Origin) { $origin = [string]$context.Origin }
        if ($null -ne $context.Username) { $username = [string]$context.Username }
        if ($null -ne $context.Instance) { $instance = [string]$context.Instance }
    }
    $echoOk = $false
    if ($Operation.Result.Ok) { $echoOk = Test-ConsoleInstanceEcho -EchoValues $Operation.Result.EchoValues -ExpectedInstance $instance }
    if ($Operation.Result.Ok -and $echoOk -and $null -ne $context) {
        try {
            $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text -FlatFields 4
            $login = ConvertFrom-ConsoleLoginPayload -Object $obj -ExpectedUsername $username
            $session = New-ConsoleSession -Origin $origin -Token $login.Token -Username $login.Username -ExpiresAt $login.ExpiresAt -ExpiresAtRaw $login.ExpiresAtRaw -Fingerprint $instance
            $success = $true
        } catch { $success = $false }
    }
    if ($success) {
        try { Save-ConsolePin -Origin $origin -Fingerprint $instance -PreviousPin $context.PreviousPin }
        catch {
            Clear-ConsoleSession -Session $session
            Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge '无法保存本机绑定' -Message '本机绑定已变化或无法保存。请检查本机记录与写入权限，再重新测试连接。'
            return
        }
        $c.PasswordBox.Text = ''
        $s.Authenticated = $true
        $s.Session = $session
        $s.Notice = ''
        $Ui.Form.DialogResult = [System.Windows.Forms.DialogResult]::OK
        $Ui.Form.Close()
        return
    }
    $badge = '需要重新测试连接'; $msg = ''
    if ($Operation.Result.Ok) {
        if (-not $echoOk) { $badge = '实例回显校验失败'; $msg = '登录响应缺少或回显了不匹配的数据实例校验头，已拒绝登录，请重新测试连接。' }
        else { $badge = '登录响应异常'; $msg = '登录响应异常，请重新测试连接后重试。' }
    } else {
        $res = $Operation.Result
        $msg = if ($res.Message) { [string]$res.Message } else { '登录失败，请重新测试连接后重试。' }
        $badge = Get-ConsoleExchangeFailureBadge -Result $res -Kind 'Login'
    }
    Set-ConsoleLoginVerificationFailed -Ui $Ui -Badge $badge -Message $msg
}

function New-ConsoleLoginWindow {
    param(
        [AllowNull()][AllowEmptyString()][string]$InitialAddress = '',
        [AllowNull()][AllowEmptyString()][string]$Notice = ''
    )
    $pal = $script:ConsolePalette
    if ($null -eq $InitialAddress) { $InitialAddress = '' }
    $InitialAddress = $InitialAddress.Trim()
    $form = [System.Windows.Forms.Form]::new()
    $form.Text = '高数 AI · 在线账号管理'
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
    $form.MaximizeBox = $false
    $form.MinimizeBox = $true
    $form.ShowInTaskbar = $true
    $form.BackColor = Get-ConsoleColor $pal.Bg
    $form.Font = New-ConsoleFont -Size 9.5
    $form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::Dpi
    $form.AutoScaleDimensions = [System.Drawing.SizeF]::new(96, 96)
    $form.ClientSize = [System.Drawing.Size]::new(540, 540)

    $root = [System.Windows.Forms.TableLayoutPanel]::new()
    $root.Dock = [System.Windows.Forms.DockStyle]::Fill
    $root.ColumnCount = 1; $root.RowCount = 2
    $root.BackColor = Get-ConsoleColor $pal.Bg
    $root.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$root.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Absolute, 108))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    $form.Controls.Add($root)

    $header = [System.Windows.Forms.Panel]::new()
    $header.Dock = [System.Windows.Forms.DockStyle]::Fill
    $header.BackColor = Get-ConsoleColor $pal.Navy
    $header.Margin = [System.Windows.Forms.Padding]::Empty
    $root.Controls.Add($header, 0, 0)
    $title = New-ConsoleLabel -Text '高数 AI · 在线账号管理' -Font (New-ConsoleFont -Size 18 -Bold $true) -ForeColor '#FFFFFF' -BackColor $pal.Navy -AutoSize $true
    $title.Location = [System.Drawing.Point]::new(30, 22)
    $header.Controls.Add($title)
    $subtitle = New-ConsoleLabel -Text '账号查询与学生管理 · 核验同一学习数据实例' -Font (New-ConsoleFont -Size 9.5) -ForeColor $pal.HeaderText -BackColor $pal.Navy -AutoSize $true
    $subtitle.Location = [System.Drawing.Point]::new(32, 64)
    $header.Controls.Add($subtitle)
    $pill = New-ConsoleLabel -Text '专用管理' -Font (New-ConsoleFont -Size 8.5 -Bold $true) -ForeColor $pal.HeaderAccent -BackColor '#12405A' -AutoSize $false -TextAlign ([System.Drawing.ContentAlignment]::MiddleCenter)
    $pill.Size = [System.Drawing.Size]::new(92, 28)
    $pill.Location = [System.Drawing.Point]::new(418, 24)
    $pill.Anchor = [System.Windows.Forms.AnchorStyles]::Top -bor [System.Windows.Forms.AnchorStyles]::Right
    $header.Controls.Add($pill)
    $accent = [System.Windows.Forms.Panel]::new()
    $accent.Dock = [System.Windows.Forms.DockStyle]::Bottom
    $accent.Height = 4
    $accent.BackColor = Get-ConsoleColor $pal.Teal
    $header.Controls.Add($accent)

    $body = [System.Windows.Forms.TableLayoutPanel]::new()
    $body.Dock = [System.Windows.Forms.DockStyle]::Fill
    $body.AutoScroll = $true
    $body.AutoSize = $false
    $body.BackColor = Get-ConsoleColor $pal.Bg
    $body.Padding = [System.Windows.Forms.Padding]::new(30, 14, 30, 12)
    $body.ColumnCount = 1
    [void]$body.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    $body.RowCount = 13
    for ($i = 0; $i -lt $body.RowCount; $i++) { [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0)) }
    $root.Controls.Add($body, 0, 1)

    $lblServer = New-ConsoleLabel -Text '学习服务器' -Font (New-ConsoleFont -Size 9.5 -Bold $true) -ForeColor $pal.Ink -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 4))
    $body.Controls.Add($lblServer, 0, 0)

    $addrRow = [System.Windows.Forms.TableLayoutPanel]::new()
    $addrRow.Dock = [System.Windows.Forms.DockStyle]::Fill
    $addrRow.AutoSize = $true
    $addrRow.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $addrRow.ColumnCount = 3; $addrRow.RowCount = 1
    $addrRow.Margin = [System.Windows.Forms.Padding]::Empty
    $addrRow.BackColor = Get-ConsoleColor $pal.Bg
    [void]$addrRow.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$addrRow.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$addrRow.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $AddressBox = New-ConsoleTextBox -Height 32 -MaxLength 512
    $AddressBox.Dock = [System.Windows.Forms.DockStyle]::Fill
    $AddressBox.Margin = [System.Windows.Forms.Padding]::new(0, 0, 8, 0)
    $AddressBox.Text = $InitialAddress
    $TestButton = New-ConsoleButton -Text '测试连接' -Style Secondary -Width 104 -Height 32 -Bold $true
    $TestButton.Margin = [System.Windows.Forms.Padding]::Empty
    $ChangeAddressButton = New-ConsoleButton -Text '更改地址' -Style Secondary -Width 92 -Height 32
    $ChangeAddressButton.Margin = [System.Windows.Forms.Padding]::Empty
    $ChangeAddressButton.Visible = $false
    $addrRow.Controls.Add($AddressBox, 0, 0)
    $addrRow.Controls.Add($TestButton, 1, 0)
    $addrRow.Controls.Add($ChangeAddressButton, 2, 0)
    $body.Controls.Add($addrRow, 0, 1)

    $VerifyBadge = New-ConsoleLabel -Text '尚未验证服务器' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 5, 0, 4))
    $body.Controls.Add($VerifyBadge, 0, 2)

    $spacer = [System.Windows.Forms.Panel]::new()
    $spacer.Height = 4; $spacer.BackColor = Get-ConsoleColor $pal.Bg; $spacer.Margin = [System.Windows.Forms.Padding]::Empty
    $body.Controls.Add($spacer, 0, 3)

    $lblLogin = New-ConsoleLabel -Text '专用管理员登录' -Font (New-ConsoleFont -Size 11.5 -Bold $true) -ForeColor $pal.Ink -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 4, 0, 2))
    $body.Controls.Add($lblLogin, 0, 4)

    $lblLoginHint = New-ConsoleLabel -Text '核验通过后，请输入已在服务器上开通的管理员用户名和密码。' -Font (New-ConsoleFont -Size 8.8) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 8))
    $body.Controls.Add($lblLoginHint, 0, 5)

    $lblUser = New-ConsoleLabel -Text '管理员用户名' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 3))
    $body.Controls.Add($lblUser, 0, 6)
    $UsernameBox = New-ConsoleTextBox -Height 32 -MaxLength 128
    $UsernameBox.Dock = [System.Windows.Forms.DockStyle]::Fill
    $UsernameBox.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 8)
    $body.Controls.Add($UsernameBox, 0, 7)
    $lblPass = New-ConsoleLabel -Text '密码' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 3))
    $body.Controls.Add($lblPass, 0, 8)
    $PasswordBox = New-ConsoleTextBox -Height 32 -MaxLength 512 -Password $true
    $PasswordBox.Dock = [System.Windows.Forms.DockStyle]::Fill
    $PasswordBox.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 6)
    $body.Controls.Add($PasswordBox, 0, 9)

    $StatusLabel = New-ConsoleLabel -Text '请填写与学习端相同的服务器根地址，点击“测试连接”自动核验。' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 2, 0, 8))
    $body.Controls.Add($StatusLabel, 0, 10)

    $LoginButton = New-ConsoleButton -Text '登录并查询' -Style Primary -Width 160 -Height 42 -Bold $true
    $LoginButton.Dock = [System.Windows.Forms.DockStyle]::Fill
    $LoginButton.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 8)
    $body.Controls.Add($LoginButton, 0, 11)

    $footer = [System.Windows.Forms.TableLayoutPanel]::new()
    $footer.Dock = [System.Windows.Forms.DockStyle]::Fill
    $footer.AutoSize = $true
    $footer.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $footer.ColumnCount = 2; $footer.RowCount = 1
    $footer.Margin = [System.Windows.Forms.Padding]::Empty
    $footer.BackColor = Get-ConsoleColor $pal.Bg
    [void]$footer.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$footer.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    $HelpButton = New-ConsoleButton -Text '使用帮助' -Style Secondary -Width 90 -Height 30
    $HelpButton.Margin = [System.Windows.Forms.Padding]::Empty
    $footer.Controls.Add($HelpButton, 0, 0)
    $privacy = New-ConsoleLabel -Text '独立验证 · 不保存账号、密码或令牌' -Font (New-ConsoleFont -Size 8.5) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -TextAlign ([System.Drawing.ContentAlignment]::MiddleRight) -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(8, 0, 0, 0))
    $footer.Controls.Add($privacy, 1, 0)
    $body.Controls.Add($footer, 0, 12)

    $ui = @{
        Kind = 'Login'; Form = $form;
        Controls = @{
            AddressBox = $AddressBox; TestButton = $TestButton; ChangeAddressButton = $ChangeAddressButton; VerifyBadge = $VerifyBadge;
            UsernameBox = $UsernameBox; PasswordBox = $PasswordBox; LoginButton = $LoginButton; StatusLabel = $StatusLabel; HelpButton = $HelpButton
        };
        State = @{
            Address = $InitialAddress; Instance = $null; PreviousPin = $null; Origin = $null; Verified = $false; Busy = $false; Authenticated = $false;
            Session = $null; ActiveOperation = $null; Notice = [string]$Notice; HelpForm = $null
        }
    }
    $form.Tag = $ui
    foreach ($name in @('AddressBox', 'TestButton', 'ChangeAddressButton', 'UsernameBox', 'PasswordBox', 'LoginButton', 'HelpButton')) { $ui.Controls[$name].Tag = $ui }

    if (-not [string]::IsNullOrEmpty($Notice)) { Set-ConsoleLoginStatus -Ui $ui -Text $Notice -Tone Info }

    $AddressBox.Add_TextChanged({ param($sender, $eventArgs) $u = $sender.Tag; if (-not $u.State.Busy -and -not $u.State.Verified) { $u.State.Address = $sender.Text.Trim() } })
    $AddressBox.Add_KeyDown({
        param($sender, $eventArgs)
        if ($eventArgs.KeyCode -eq [System.Windows.Forms.Keys]::Enter) {
            $eventArgs.SuppressKeyPress = $true
            $u = $sender.Tag
            if ($u.State.Verified -and -not $u.State.Busy) { if ($u.Controls.UsernameBox.Enabled) { try { [void]$u.Controls.UsernameBox.Focus() } catch { } } }
            elseif (-not $u.State.Busy) { Invoke-ConsoleLoginTestConnection -Ui $u }
        }
    })
    $TestButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleLoginTestConnection -Ui $sender.Tag })
    $ChangeAddressButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleLoginChangeAddress -Ui $sender.Tag })
    $UsernameBox.Add_TextChanged({ param($sender, $eventArgs) Update-ConsoleLoginUi -Ui $sender.Tag })
    $PasswordBox.Add_TextChanged({ param($sender, $eventArgs) Update-ConsoleLoginUi -Ui $sender.Tag })
    $LoginButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleLoginSubmit -Ui $sender.Tag })
    $HelpButton.Add_Click({ param($sender, $eventArgs) Open-ConsoleHelpWindow -Ui $sender.Tag })
    $form.Add_Shown({
        param($sender, $eventArgs)
        Set-ConsoleWindowWithinScreen -Form $sender
        $u = $sender.Tag
        if (-not $u.State.Verified -and -not $u.State.Busy) {
            try {
                if ($u.Controls.AddressBox.Text.Trim().Length -eq 0) { [void]$u.Controls.AddressBox.Focus() }
                else { [void]$u.Controls.TestButton.Focus() }
            } catch { }
        }
    })
    $form.Add_FormClosing({
        param($sender, $eventArgs)
        $u = $sender.Tag
        if ($null -ne $u.State.ActiveOperation) { Stop-ConsoleOperation -Operation $u.State.ActiveOperation }
        if ($null -ne $u.State.HelpForm -and -not $u.State.HelpForm.IsDisposed) { try { $u.State.HelpForm.Close() } catch { } }
        $u.Controls.PasswordBox.Text = ''
        $u.Controls.UsernameBox.Text = ''
    })

    Update-ConsoleLoginUi -Ui $ui
    return $ui
}

function New-ConsoleHelpWindow {
    param([Parameter(Mandatory)]$OwnerForm)
    $pal = $script:ConsolePalette
    $form = [System.Windows.Forms.Form]::new()
    $form.Text = '使用帮助 · 高数 AI 在线账号管理'
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterParent
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.ShowInTaskbar = $false
    $form.BackColor = Get-ConsoleColor $pal.Bg
    $form.Font = New-ConsoleFont -Size 9.3
    $form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::Dpi
    $form.AutoScaleDimensions = [System.Drawing.SizeF]::new(96, 96)
    $form.ClientSize = [System.Drawing.Size]::new(610, 600)
    $form.Owner = $OwnerForm

    $root = [System.Windows.Forms.TableLayoutPanel]::new()
    $root.Dock = [System.Windows.Forms.DockStyle]::Fill
    $root.ColumnCount = 1; $root.RowCount = 3
    $root.BackColor = Get-ConsoleColor $pal.Bg
    [void]$root.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Absolute, 58))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Absolute, 54))
    $form.Controls.Add($root)

    $header = [System.Windows.Forms.Panel]::new()
    $header.Dock = [System.Windows.Forms.DockStyle]::Fill; $header.BackColor = Get-ConsoleColor $pal.Navy; $header.Margin = [System.Windows.Forms.Padding]::Empty
    $root.Controls.Add($header, 0, 0)
    $title = New-ConsoleLabel -Text '使用帮助 · 在线账号管理' -Font (New-ConsoleFont -Size 14 -Bold $true) -ForeColor '#FFFFFF' -BackColor $pal.Navy -Dock ([System.Windows.Forms.DockStyle]::Fill) -Padding ([System.Windows.Forms.Padding]::new(22, 0, 22, 0))
    $header.Controls.Add($title)

    $scroll = [System.Windows.Forms.Panel]::new()
    $scroll.Dock = [System.Windows.Forms.DockStyle]::Fill; $scroll.AutoScroll = $true; $scroll.BackColor = Get-ConsoleColor $pal.Bg; $scroll.Padding = [System.Windows.Forms.Padding]::new(22, 14, 22, 10)
    $root.Controls.Add($scroll, 0, 1)
    $content = [System.Windows.Forms.TableLayoutPanel]::new()
    $content.Dock = [System.Windows.Forms.DockStyle]::Top
    $content.AutoSize = $true; $content.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $content.ColumnCount = 1; $content.BackColor = Get-ConsoleColor $pal.Bg; $content.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$content.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    $scroll.Controls.Add($content)
    $sections = @(
        @{ Title = '连接与登录'; Body = '填写与学习端相同的服务器根地址，点击“测试连接”。工具自动核验服务、版本和数据实例，核验通过后才能输入专用管理员用户名与密码。首次登录成功后，工具会在当前 Windows 用户下记住该地址对应的数据实例。同一地址的数据实例发生变化时，请先向维护者确认；不确定时选择“否”。选择“是”并成功登录后才会更新绑定。登录与每次刷新时都会重新核对数据实例。除本机回环地址 127.0.0.1、localhost、::1 可使用 http:// 测试外，其他服务器必须使用 https://。' },
        @{ Title = '谁可以登录与查看（本体免费与暂无学生）'; Body = '只有服务器本机审核开通的专用管理员账号（最多 2 名）可以登录本工具。高数本体永久免费、无会员；自助注册的新人须先分享满 3 位独立访客才能注册，注册后仍须填写问卷才能使用；历史普通账号无需补做、直接免费可用；管理员豁免。列表展示该数据实例的未删除账号（含管理员），管理员行在门槛与进度处显示“免做”；新学生类型显示“本体免费”，旧类型（测试服、试用、付费、未开通）仅表示历史记录，不代表当前会员或使用限制。若库内只有管理员、学生为零，工具会显示“暂无学生账号”提示（注册总数与管理员数相同），这属于正常数据，不等于筛选无结果；筛选无结果会明确显示“当前筛选没有符合条件的账号”并列出库内总数与管理员数。列表不展示邮箱、密保、邀请码、问卷内容、IP、设备名、密码哈希、API Key 或密钥。' },
        @{ Title = '实例核验与错误提示'; Body = '工具会明确区分：目标不是高数 AI 学习服务、服务接口版本不兼容、服务器没有所需接口（HTTP 404，可能是旧版本或其他服务）、数据实例已变化或无法确认（HTTP 409）、主机实例标记缺失/与数据库不一致/暂不可用（HTTP 503）、网络连接失败、TLS/证书校验失败、服务器返回重定向（不跟随），以及账号不可用（401）。失败时不会自动改连其他地址或端口；错误会清空当前显示，实例或服务核验失效时会退回登录并重新测试连接。工具不显示、不保存令牌，也不回显服务端原始错误。' },
        @{ Title = '如何理解使用状态与网页会话'; Body = '学生账号停用后不能登录；启用后原问卷要求不变。自助注册未完成问卷时为“待问卷”，管理员新增及历史豁免账号显示“免做”。本体免费，历史套餐与历史到期不限制使用。有效网页会话仅表示存在未过期、未撤销的网页登录，不代表此刻在线。管理工具登录不计入网页会话。' },
        @{ Title = '如何管理学生'; Body = '点击“新增账号”“管理选中”或“回收站”，首次使用需重新输入本人管理员密码，授权最多 10 分钟。仅可管理普通学生。手工新增直接开通。修改资料可改名、更换或清空邮箱。重置密码同时清除原密保。删除仅移入回收站，还原回删除前的正常或停用状态，不恢复旧会话。每次须填写原因并核对预览后确认；结果不确定时请先刷新核实，切勿重复提交。旧服务器仍可查询。专用管理员最多 2 名，仅在部署服务器本机维护。' },
        @{ Title = '隐私、刷新与失败处理'; Body = '工具不保存用户名、密码、令牌或账号列表，不写日志，不支持导出，也不会将凭据发送到未经核对的服务地址。退出、切换站点、身份失效或查询失败时会清空当前显示并尽量注销（仅目录退出不带实例头）；查询失败时不会把旧数据当成最新结果。可手动“立即刷新”，或勾选“每 30 秒自动刷新”。' }
    )
    $rowIndex = 0
    foreach ($section in $sections) {
        $content.RowCount = $rowIndex + 2
        [void]$content.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
        [void]$content.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
        $heading = New-ConsoleLabel -Text $section.Title -Font (New-ConsoleFont -Size 10.2 -Bold $true) -ForeColor $pal.TealDark -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 6, 0, 3))
        $paragraph = New-ConsoleLabel -Text $section.Body -Font (New-ConsoleFont -Size 9.3) -ForeColor $pal.Ink -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 6))
        $content.Controls.Add($heading, 0, $rowIndex)
        $content.Controls.Add($paragraph, 0, $rowIndex + 1)
        $rowIndex += 2
    }

    $footer = [System.Windows.Forms.TableLayoutPanel]::new()
    $footer.Dock = [System.Windows.Forms.DockStyle]::Fill; $footer.BackColor = Get-ConsoleColor $pal.Surface; $footer.Margin = [System.Windows.Forms.Padding]::Empty
    $footer.Padding = [System.Windows.Forms.Padding]::new(18, 10, 18, 10)
    $footer.ColumnCount = 2; $footer.RowCount = 1
    [void]$footer.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$footer.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $root.Controls.Add($footer, 0, 2)
    $footHint = New-ConsoleLabel -Text '仅管理普通学生 · 操作前请核对目标' -Font (New-ConsoleFont -Size 8.5) -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill)
    $footer.Controls.Add($footHint, 0, 0)
    $CloseButton = New-ConsoleButton -Text '知道了' -Style Primary -Width 96 -Height 32 -Bold $true
    $CloseButton.Margin = [System.Windows.Forms.Padding]::Empty
    $CloseButton.Tag = $form
    $CloseButton.Add_Click({ param($sender, $eventArgs) $sender.Tag.Close() })
    $footer.Controls.Add($CloseButton, 1, 0)
    $form.AcceptButton = $CloseButton
    $form.CancelButton = $CloseButton
    $form.Add_Shown({ param($sender, $eventArgs) Set-ConsoleWindowWithinScreen -Form $sender })
    return $form
}

function Open-ConsoleHelpWindow {
    param([Parameter(Mandatory)]$Ui)
    if ($null -ne $Ui.State.HelpForm -and -not $Ui.State.HelpForm.IsDisposed) {
        try { $Ui.State.HelpForm.Activate() } catch { }
        return
    }
    $help = New-ConsoleHelpWindow -OwnerForm $Ui.Form
    $Ui.State.HelpForm = $help
    $help.Show($Ui.Form)
}

function Set-ConsoleDashboardNav {
    param([Parameter(Mandatory)]$Ui, [bool]$PrevEnabled, [bool]$NextEnabled)
    Set-ConsoleButtonState -Button $Ui.Controls.PrevButton -Enabled $PrevEnabled -Style Secondary
    Set-ConsoleButtonState -Button $Ui.Controls.NextButton -Enabled $NextEnabled -Style Secondary
}

function Set-ConsoleSummaryLabels {
    param([Parameter(Mandatory)]$Ui, $Summary)
    $labels = $Ui.Controls.SummaryValues
    $map = @{ total = 'Total'; admins = 'Admins'; ready = 'Ready'; pending = 'Pending'; valid_sessions = 'ValidSessions' }
    foreach ($key in $map.Keys) {
        $label = $labels[$map[$key]]
        if ($null -eq $Summary) { $label.Text = '—' }
        else { $label.Text = ([long]$Summary[$key]).ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture) }
    }
    if ($labels.ContainsKey('Students')) {
        $studentLabel = $labels['Students']
        if ($null -eq $Summary) { $studentLabel.Text = '—' }
        else {
            $students = [Math]::Max(0, [long]$Summary['total'] - [long]$Summary['admins'])
            $studentLabel.Text = $students.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture)
        }
    }
}

function Set-ConsoleDashboardLoading {
    param([Parameter(Mandatory)]$Ui, [string]$Message = '正在加载账号数据…')
    Clear-ConsoleDashboardDisplay -Ui $Ui
    $Ui.State.Loading = $true
    $Ui.Controls.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Muted
    $Ui.Controls.StateLabel.Text = $Message
    $Ui.Controls.StateLabel.Visible = $true
    $Ui.Controls.StateLabel.BringToFront()
}

function Clear-ConsoleDashboardDisplay {
    param([Parameter(Mandatory)]$Ui)
    $c = $Ui.Controls; $s = $Ui.State
    $s.Populating = $true
    try { $c.Grid.Rows.Clear() } finally { $s.Populating = $false }
    $s.Items = @(); $s.Total = 0; $s.Summary = $null; $s.AsOf = $null; $s.AsOfRaw = $null; $s.TotalPages = 1; $s.Loading = $false
    Set-ConsoleSummaryLabels -Ui $Ui -Summary $null
    $c.TotalLabel.Text = '匹配总数：—'
    $c.AsOfLabel.Text = '服务端更新：—'
    $c.PageLabel.Text = '第 — / — 页'
    Set-ConsoleDashboardNav -Ui $Ui -PrevEnabled $false -NextEnabled $false
    $c.DetailLabel.Text = '选择一行可查看完整时间（含服务器时区）与进度详情。'
    $c.Grid.Visible = $false
    $c.StateLabel.Visible = $true
    $c.StateLabel.BringToFront()
    $c.NoticePanel.Visible = $false
    $c.NoticeLabel.Text = ''
    if ($c.ContainsKey('StudentHintLabel')) { $c.StudentHintLabel.Visible = $false; $c.StudentHintLabel.Text = '' }
}

function Show-ConsoleDashboardNotice {
    param([Parameter(Mandatory)]$Ui, [string]$Message)
    $c = $Ui.Controls
    $c.NoticeLabel.Text = $Message
    $c.NoticePanel.Visible = $true
    try { $c.NoticePanel.Parent.PerformLayout() } catch { }
}

function Show-ConsoleDashboardFailure {
    param([Parameter(Mandatory)]$Ui, [string]$Message)
    $c = $Ui.Controls; $s = $Ui.State
    Clear-ConsoleDashboardDisplay -Ui $Ui
    $c.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Error
    $c.StateLabel.Text = ('当前未显示账号数据，避免把旧数据误作最新。' + "`r`n" + $Message + "`r`n" + '可点击“立即刷新”重试。')
    $c.StateLabel.Visible = $true
    $c.StateLabel.BringToFront()
    if ($s.ControlNotice) { $Message = $s.ControlNotice + ' ' + $Message; $s.ControlNotice = $null }
    $c.NoticeLabel.Text = ($Message + ' 当前显示已清空，请稍后刷新重试。')
    $c.NoticePanel.Visible = $true
    $c.PageLabel.Text = ('第 {0} 页' -f $s.Query.page)
    try { $c.NoticePanel.Parent.PerformLayout() } catch { }
}

function Update-ConsoleDashboardSelection {
    param([Parameter(Mandatory)]$Ui)
    $c = $Ui.Controls
    $item = $null
    if ($null -ne $c.Grid.CurrentRow -and $null -ne $c.Grid.CurrentRow.Tag) { $item = $c.Grid.CurrentRow.Tag }
    if ($null -eq $item) {
        $c.DetailLabel.Text = '选择一行可查看完整时间（含服务器时区）与进度详情。'
        return
    }
    $accessCode = Get-ConsoleItemAccess -Item $item
    $name = ConvertTo-ConsoleDisplayText -Text $item.username -MaxLength 80
    if ([string]::IsNullOrEmpty($name)) { $name = '（未命名）' }
    $created = Format-ConsoleTime -Value $item.created_at -Full
    $last = if ($null -ne $item.last_login_at) { Format-ConsoleTime -Value $item.last_login_at -Full } else { '暂无记录' }
    $expiry = if ($item.kind -eq 'admin') { '—（管理员无到期限制）' }
              elseif ($null -ne $item.plan_expires_at) { Format-ConsoleTime -Value $item.plan_expires_at -Full }
              else { '—' }
    $parts = @(
        ('已选 ID {0}' -f $item.id), $name, (Get-ConsoleKindLabel -Kind $item.kind), (Get-ConsoleAccessLabel -Access $accessCode),
        ('注册 ' + $created), ('最近网页登录 ' + $last), ('历史到期记录 ' + $expiry),
        ('问卷及转发 ' + (Get-ConsoleProgressText -Item $item)), ('有效网页会话 ' + $(if ($item.has_session) { '有效' } else { '无' }))
    )
    $c.DetailLabel.Text = ($parts -join ' · ')
}

function Populate-ConsoleDashboardGrid {
    param([Parameter(Mandatory)]$Ui)
    $pal = $script:ConsolePalette
    $c = $Ui.Controls; $s = $Ui.State
    $grid = $c.Grid
    $s.Populating = $true
    try {
        $grid.Rows.Clear()
        foreach ($item in @($s.Items)) {
            $accessCode = Get-ConsoleItemAccess -Item $item
            $name = ConvertTo-ConsoleDisplayText -Text $item.username -MaxLength 80
            if ([string]::IsNullOrEmpty($name)) { $name = '（未命名）' }
            $lastLogin = if ($null -ne $item.last_login_at) { Format-ConsoleTime -Value $item.last_login_at } else { '暂无记录' }
            $expiry = if ($item.kind -eq 'admin') { '—' } elseif ($null -ne $item.plan_expires_at) { Format-ConsoleTime -Value $item.plan_expires_at } else { '—' }
            $values = @(
                $name, [string]$item.id, (Get-ConsoleKindLabel -Kind $item.kind), (Get-ConsoleAccessLabel -Access $accessCode),
                (Format-ConsoleTime -Value $item.created_at), $lastLogin, $expiry, (Get-ConsoleProgressText -Item $item),
                $(if ($item.has_session) { '有效' } else { '无' })
            )
            $rowIndex = $grid.Rows.Add([object[]]$values)
            $row = $grid.Rows[$rowIndex]
            $row.Tag = $item
            $row.Cells[0].ToolTipText = (ConvertTo-ConsoleDisplayText -Text $item.username -MaxLength 200)
            $row.Cells[7].ToolTipText = (Get-ConsoleProgressText -Item $item)
            $accessColor = switch ($accessCode) { 'ready' { $pal.TealDark } 'pending' { $pal.Amber } 'expired' { $pal.Error } default { $pal.Muted } }
            $row.Cells[3].Style.ForeColor = Get-ConsoleColor $accessColor
            $row.Cells[3].Style.Font = $Ui.GridBoldFont
            $sessionColor = if ($item.has_session) { $pal.TealDark } else { $pal.Muted }
            $row.Cells[8].Style.ForeColor = Get-ConsoleColor $sessionColor
            if ($item.has_session) { $row.Cells[8].Style.Font = $Ui.GridBoldFont }
            if ($item.kind -eq 'admin') {
                $row.Cells[2].Style.ForeColor = Get-ConsoleColor $pal.TealDark
                $row.Cells[2].Style.Font = $Ui.GridBoldFont
                $row.Cells[3].Style.ForeColor = Get-ConsoleColor $pal.TealDark
            }
        }
        $grid.ClearSelection()
        if ($grid.Rows.Count -gt 0) {
            $grid.CurrentCell = $grid.Rows[0].Cells[0]
            $grid.Rows[0].Selected = $true
        }
    } finally { $s.Populating = $false }
    Update-ConsoleDashboardSelection -Ui $Ui
}

function Measure-ConsoleFilterHeight {
    param([Parameter(Mandatory)]$Ui)
    $flow = $Ui.Controls.Filters
    $width = $flow.Width
    if ($width -le 0) { return 0 }
    $pad = $flow.Padding
    $innerW = [Math]::Max(1, $width - $pad.Left - $pad.Right - 1)
    $x = 0; $rowH = 0; $total = 0
    foreach ($ctrl in $flow.Controls) {
        if (-not $ctrl.Visible) { continue }
        $w = $ctrl.Width + $ctrl.Margin.Left + $ctrl.Margin.Right
        $h = $ctrl.Height + $ctrl.Margin.Top + $ctrl.Margin.Bottom
        if ($x -gt 0 -and ($x + $w) -gt $innerW) { $total += $rowH; $x = 0; $rowH = 0 }
        $x += $w
        if ($h -gt $rowH) { $rowH = $h }
    }
    $total += $rowH
    return [int]($total + $pad.Top + $pad.Bottom + 1)
}

function Update-ConsoleDashboardFilterHeight {
    param([Parameter(Mandatory)]$Ui)
    $flow = $Ui.Controls.Filters
    $border = $flow.Parent
    $need = (Measure-ConsoleFilterHeight -Ui $Ui) + 2
    if ($need -le 2) { return $false }
    if ($border.Height -ne $need) { $border.Height = $need; return $true }
    return $false
}

function Update-ConsoleDashboardLayout {
    param([Parameter(Mandatory)]$Ui)
    if ($Ui.LayoutGuard) { return }
    $scroll = $Ui.Controls.BodyScroll; $body = $Ui.Controls.Body
    if ($null -eq $scroll -or $null -eq $body -or $scroll.IsDisposed -or $body.IsDisposed) { return }
    $Ui.LayoutGuard = $true
    try {
        $dpi = 96
        try { if ($body.DeviceDpi -gt 0) { $dpi = $body.DeviceDpi } } catch { }
        $scale = [double]$dpi / 96.0
        if ($scale -lt 1.0) { $scale = 1.0 }
        $minW = [int][Math]::Round(960 * $scale)
        $minH = [int][Math]::Round(430 * $scale)
        for ($i = 0; $i -lt 2; $i++) {
            $availW = [Math]::Max(200, $scroll.ClientSize.Width)
            $availH = [Math]::Max(160, $scroll.ClientSize.Height)
            $newW = [Math]::Max($availW, $minW)
            $newH = [Math]::Max($availH, $minH)
            $changed = $false
            if ($body.Width -ne $newW) { $body.Width = $newW; $changed = $true }
            if ($body.Height -ne $newH) { $body.Height = $newH; $changed = $true }
            if ($changed) { $body.PerformLayout(); $scroll.PerformLayout() } else { break }
        }
        $body.PerformLayout()
        if (Update-ConsoleDashboardFilterHeight -Ui $Ui) { $body.PerformLayout() }
    } finally { $Ui.LayoutGuard = $false }
}

function Get-ConsoleSelectedValue {
    param($Combo, [string[]]$Values)
    $index = $Combo.SelectedIndex
    if ($index -ge 0 -and $index -lt $Values.Count) { return $Values[$index] }
    return 'all'
}

function Get-ConsoleDashboardQueryFromControls {
    param([Parameter(Mandatory)]$Ui, [int]$Page = 1)
    $c = $Ui.Controls
    $text = $c.SearchBox.Text.Trim()
    if ($text.Length -gt $script:ConsoleMaxQueryLength) { return $null }
    return @{
        page = [int]$Page; page_size = [int]$script:ConsolePageSize;
        kind = (Get-ConsoleSelectedValue -Combo $c.KindFilter -Values $script:ConsoleKindValues);
        access = (Get-ConsoleSelectedValue -Combo $c.AccessFilter -Values $script:ConsoleAccessFilterValues);
        session = (Get-ConsoleSelectedValue -Combo $c.SessionFilter -Values $script:ConsoleSessionValues);
        q = $text
    }
}

function Stop-ConsoleDashboardTimers {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($null -ne $s.AutoTimer) { try { $s.AutoTimer.Stop() } catch { } }
    if ($null -ne $s.SessionTimer) { try { $s.SessionTimer.Stop() } catch { } }
}

function Set-ConsoleDashboardInteractivity {
    param([Parameter(Mandatory)]$Ui, [bool]$Enabled)
    $c = $Ui.Controls
    foreach ($name in @('SearchBox', 'KindFilter', 'AccessFilter', 'SessionFilter', 'AutoRefreshCheck')) { $c[$name].Enabled = $Enabled }
    foreach ($button in @($c.CreateButton, $c.ManageButton, $c.TrashButton)) { $button.Enabled = $Enabled }
    Set-ConsoleButtonState -Button $c.QueryButton -Enabled $Enabled -Style Primary
    Set-ConsoleButtonState -Button $c.ClearButton -Enabled $Enabled -Style Secondary
    Set-ConsoleButtonState -Button $c.RefreshButton -Enabled $Enabled -Style Secondary
    Set-ConsoleButtonState -Button $c.PrevButton -Enabled $false -Style Secondary
    Set-ConsoleButtonState -Button $c.NextButton -Enabled $false -Style Secondary
    Set-ConsoleButtonState -Button $c.HelpButton -Enabled $Enabled -Style Ghost
    Set-ConsoleButtonState -Button $c.LogoutButton -Enabled $Enabled -Style Ghost
}

function Start-ConsoleDashboardQuery {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)][hashtable]$Query)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.ControlBusy -or $s.Exiting -or $null -eq $s.Session) { return }
    if ($null -ne $s.ActiveOperation) { Stop-ConsoleOperation -Operation $s.ActiveOperation }
    if ([DateTimeOffset]::UtcNow -ge $s.Session.ExpiresAt) {
        Start-ConsoleDashboardLogout -Ui $Ui -Reason 'Expired' -Notice '登录已过期，请重新测试连接并登录。' -TimeoutMs 1500 -ForAppExit $false
        return
    }
    $path = $null
    try { $path = Get-ConsoleUsersPathAndQuery -Page ([int]$Query.page) -PageSize ([int]$Query.page_size) -Kind ([string]$Query.kind) -Access ([string]$Query.access) -Session ([string]$Query.session) -Query ([string]$Query.q) } catch {
        Show-ConsoleDashboardFailure -Ui $Ui -Message '查询条件无效，请调整筛选条件后重试。'
        return
    }
    $s.Query = @{ page = [int]$Query.page; page_size = [int]$script:ConsolePageSize; kind = [string]$Query.kind; access = [string]$Query.access; session = [string]$Query.session; q = [string]$Query.q }
    Set-ConsoleDashboardLoading -Ui $Ui -Message '正在加载账号数据…'
    $origin = [string]$s.Session.Origin
    $token = [string]$s.Session.Token
    $instance = ''
    if ($s.Session.ContainsKey('Instance')) { $instance = [string]$s.Session.Instance }
    if (-not (Test-ConsoleFingerprint $instance)) {
        Close-ConsoleDashboardUnauthorized -Ui $Ui -Notice '管理员会话缺少有效的数据实例核验信息，已清空显示，请重新测试连接并登录。' -Reason 'Reverify'
        return
    }
    [void](Start-ConsoleExchange -Owner $Ui -Method 'GET' -Origin $origin -PathAndQuery $path -BearerToken $token -Fingerprint $instance -Kind 'Users' -TimeoutMs 12000 -MaxBytes 524288 -Context $s.Query.Clone() -OnComplete { param($op) Complete-ConsoleDashboardQuery -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleDashboardQuery {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting) { return }
    $s.Loading = $false
    if (-not $Operation.Result.Ok) {
        $res = $Operation.Result
        if ($res.ErrorCode -eq 'http') {
            $statusCode = [int]$res.StatusCode
            if ($statusCode -eq 401) {
                Close-ConsoleDashboardUnauthorized -Ui $Ui
                return
            }
            if ($statusCode -eq 409 -or $statusCode -eq 503 -or $statusCode -eq 404) {
                $instanceMsg = if ($res.Message) { [string]$res.Message } else { '数据实例核验失败。' }
                Close-ConsoleDashboardUnauthorized -Ui $Ui -Notice ($instanceMsg + ' 已清空显示，请重新测试连接并登录。') -Reason 'Reverify'
                return
            }
        }
        $message = if ($res.Message) { [string]$res.Message } else { '查询失败，请稍后重试。' }
        Show-ConsoleDashboardFailure -Ui $Ui -Message $message
        return
    }
    $expectedInstance = ''
    if ($null -ne $s.Session -and $s.Session.ContainsKey('Instance')) { $expectedInstance = [string]$s.Session.Instance }
    if (-not (Test-ConsoleInstanceEcho -EchoValues $Operation.Result.EchoValues -ExpectedInstance $expectedInstance)) {
        Close-ConsoleDashboardUnauthorized -Ui $Ui -Notice '服务器响应缺少或回显了不匹配的数据实例校验头，已清空显示并拒绝该响应，请重新测试连接并登录。' -Reason 'Reverify'
        return
    }
    $query = $Operation.Context
    $payload = $null
    try {
        $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text
        $payload = ConvertFrom-ConsoleUsersPayload -Object $obj -ExpectedPage ([int]$query.page) -ExpectedPageSize ([int]$query.page_size)
    } catch {
        Show-ConsoleDashboardFailure -Ui $Ui -Message '服务器返回的数据格式异常，请稍后重试。'
        return
    }
    $s.Query = $query
    $s.Items = @($payload.Items)
    $s.Total = [long]$payload.Total
    $s.Summary = $payload.Summary
    $s.AsOfRaw = $payload.AsOfRaw
    $s.AsOf = $payload.AsOf
    $s.TotalPages = [Math]::Max(1, [int][Math]::Ceiling([double]$payload.Total / [double]$script:ConsolePageSize))
    $c.NoticePanel.Visible = $false
    $c.NoticeLabel.Text = ''
    if ($s.ControlNotice) { Show-ConsoleDashboardNotice $Ui $s.ControlNotice; $s.ControlNotice = $null }
    Set-ConsoleSummaryLabels -Ui $Ui -Summary $s.Summary
    $summaryTotal = [long]$s.Summary.total
    $summaryAdmins = [long]$s.Summary.admins
    if ($summaryAdmins -eq $summaryTotal) {
        if ($summaryTotal -gt 0) { $c.StudentHintLabel.Text = '暂无学生账号（当前实例全部为管理员；请确认服务器地址与学习端一致）' }
        else { $c.StudentHintLabel.Text = '暂无学生账号（当前实例尚无注册账号；请确认服务器地址与学习端一致）' }
        $c.StudentHintLabel.Visible = $true
    } else {
        $c.StudentHintLabel.Text = ''
        $c.StudentHintLabel.Visible = $false
    }
    $c.TotalLabel.Text = ('匹配总数：{0} 条' -f ([long]$s.Total).ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture))
    $c.AsOfLabel.Text = ('服务端更新：' + (Format-ConsoleTime -Value $s.AsOf -Full))
    $c.PageLabel.Text = ('第 {0} / {1} 页' -f $s.Query.page, $s.TotalPages)
    Set-ConsoleDashboardNav -Ui $Ui -PrevEnabled ($s.Query.page -gt 1) -NextEnabled ($s.Query.page -lt $s.TotalPages)
    Populate-ConsoleDashboardGrid -Ui $Ui
    if ($s.Items.Count -gt 0) {
        $c.StateLabel.Visible = $false
        $c.Grid.Visible = $true
    } else {
        $c.Grid.Visible = $false
        $c.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Muted
        if ([long]$s.Total -eq 0) {
            if ($summaryTotal -eq 0) {
                $c.StateLabel.Text = ('该数据实例尚无注册账号（管理员与学生均为 0）。' + "`r`n" + '请确认服务器地址与学习端一致，稍后可点击“立即刷新”重试。')
            } else {
                if ($summaryAdmins -eq $summaryTotal) {
                    $detail = ('库内共有 {0} 个账号，全部为管理员（暂无学生账号）。' -f $summaryTotal.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture))
                } else {
                    $detail = ('库内共有 {0} 个账号（其中管理员 {1} 个）。' -f $summaryTotal.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture), $summaryAdmins.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture))
                }
                $c.StateLabel.Text = ('当前筛选没有符合条件的账号。' + "`r`n" + $detail + '可调整查询关键词或筛选条件后重试。')
            }
        } else {
            $c.StateLabel.Text = (('当前页没有数据（匹配总数 {0} 条，共 {1} 页）。' -f ([long]$s.Total).ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture), [int]$s.TotalPages) + "`r`n" + '请返回上一页或点击“立即刷新”。')
        }
        $c.StateLabel.Visible = $true
        $c.StateLabel.BringToFront()
    }
}

function Invoke-ConsoleDashboardSearch {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($s.Exiting) { return }
    $query = Get-ConsoleDashboardQueryFromControls -Ui $Ui -Page 1
    if ($null -eq $query) { Show-ConsoleDashboardNotice -Ui $Ui -Message '关键词最长 64 个字符，请缩短后重试。'; return }
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardFilterChanged {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($s.Exiting -or $s.SyncingControls -or -not $s.Initialized) { return }
    $query = Get-ConsoleDashboardQueryFromControls -Ui $Ui -Page 1
    if ($null -eq $query) { Show-ConsoleDashboardNotice -Ui $Ui -Message '关键词最长 64 个字符，请缩短后重试。'; return }
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardClear {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting) { return }
    $s.SyncingControls = $true
    try {
        $c.SearchBox.Text = ''
        $c.KindFilter.SelectedIndex = 0
        $c.AccessFilter.SelectedIndex = 0
        $c.SessionFilter.SelectedIndex = 0
    } finally { $s.SyncingControls = $false }
    $query = Get-ConsoleDashboardQueryFromControls -Ui $Ui -Page 1
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardRefresh {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($s.Exiting) { return }
    $query = $s.Query.Clone()
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardPage {
    param([Parameter(Mandatory)]$Ui, [int]$Delta)
    $s = $Ui.State
    if ($s.Exiting -or $s.Loading) { return }
    $newPage = [int]$s.Query.page + $Delta
    if ($newPage -lt 1 -or $newPage -gt $s.TotalPages) { return }
    $s.Query.page = $newPage
    $query = $s.Query.Clone()
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardAutoRefreshChanged {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting -or -not $s.Initialized) { return }
    if ($null -eq $s.AutoTimer) { return }
    if ($c.AutoRefreshCheck.Checked -and $null -ne $s.Session) { if (-not $s.AutoTimer.Enabled) { $s.AutoTimer.Start() } }
    else { $s.AutoTimer.Stop() }
}

function Invoke-ConsoleDashboardAutoTick {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($s.ControlBusy -or $s.Exiting -or $s.Loading -or $null -ne $s.ActiveOperation -or $null -eq $s.Session) { return }
    if ([DateTimeOffset]::UtcNow -ge $s.Session.ExpiresAt) {
        Start-ConsoleDashboardLogout -Ui $Ui -Reason 'Expired' -Notice '登录已过期，请重新测试连接并登录。' -TimeoutMs 1500 -ForAppExit $false
        return
    }
    $query = $s.Query.Clone()
    Start-ConsoleDashboardQuery -Ui $Ui -Query $query
}

function Invoke-ConsoleDashboardSessionTick {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State
    if ($s.Exiting -or $null -eq $s.Session) { return }
    $now = [DateTimeOffset]::UtcNow
    if ($s.ControlSession -and ($now -ge $s.ControlSession.ExpiresAt -or $now -ge $s.Session.ExpiresAt)) { Clear-ConsoleControl $Ui }
    if ($s.ControlBusy) {
        if ($now -ge $s.Session.ExpiresAt -and $s.Dialog) { $s.Dialog.Close() }
        return
    }
    if ([DateTimeOffset]::UtcNow -ge $s.Session.ExpiresAt) {
        Start-ConsoleDashboardLogout -Ui $Ui -Reason 'Expired' -Notice '登录已过期，请重新测试连接并登录。' -TimeoutMs 1500 -ForAppExit $false
    }
}

function Close-ConsoleDashboardUnauthorized {
    param([Parameter(Mandatory)]$Ui, [string]$Notice = '登录状态已失效，请重新测试连接并登录。', [ValidateSet('Expired', 'Reverify')][string]$Reason = 'Expired')
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting) { return }
    $origin = [string]$s.NextAddress
    $oldSession = $s.Session
    $s.Exiting = $true
    Clear-ConsoleControl $Ui
    Stop-ConsoleDashboardTimers -Ui $Ui
    if ($null -ne $s.ActiveOperation) { Stop-ConsoleOperation -Operation $s.ActiveOperation }
    Clear-ConsoleDashboardDisplay -Ui $Ui
    if ($Reason -eq 'Reverify') { $c.StateLabel.Text = '连接或数据实例核验已失效，正在返回登录并重新核验…' }
    else { $c.StateLabel.Text = '管理员身份已失效，正在返回登录…' }
    $c.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Error
    $c.StateLabel.Visible = $true
    $c.StateLabel.BringToFront()
    $s.Session = $null
    if ($null -ne $oldSession) { Clear-ConsoleSession -Session $oldSession }
    $s.EndReason = $Reason
    $s.NextAddress = $origin
    $s.NextNotice = $Notice
    $s.AllowClose = $true
    try { $Ui.Form.Close() } catch { }
}

# 管理协议不复用目录令牌。所有请求都固定到本次登录已核验的地址和实例。
$script:ControlLabels = @{ create='新增账号'; update='修改资料'; reset_password='重置密码'; disable='停用'; enable='启用'; delete='删除'; restore='还原' }
$script:ControlStates = @{ active='正常'; disabled='已停用'; deleted='已删除' }

function Clear-ConsoleControl {
    param($Ui)
    $s = $Ui.State
    Clear-ConsoleSession $s.ControlSession
    $s.ControlSession = $null
    $Ui.Controls.ModeLabel.Text = '查询模式'
    if ($s.Dialog -and $s.Dialog.Name -in @('ControlEdit','ControlTrash')) {
        $s.ControlNotice = '操作授权已过期，请重新进入并验证。'
        $s.Dialog.Close()
    }
}

function Assert-ConsoleStudent {
    param($User)
    Assert-ConsoleExactKeys $User @('id','username','email_masked','status','version','restore_status')
    if ((ConvertTo-ConsoleCount $User.id) -lt 1 -or (ConvertTo-ConsoleCount $User.version) -lt 1 -or
        $User.username -isnot [string] -or $User.username -cnotmatch '\A[A-Za-z0-9_\u4e00-\u9fff]{2,32}\z' -or
        $User.email_masked -isnot [string] -or $User.email_masked -cnotin @('','***','***@***') -or
        $User.status -isnot [string] -or $User.status -cnotin @('active','disabled','deleted')) { throw 'invalid student' }
    if ($User.status -eq 'deleted') {
        if ($User.restore_status -isnot [string] -or $User.restore_status -cnotin @('active','disabled')) { throw 'invalid restore status' }
    } elseif ($null -ne $User.restore_status) { throw 'unexpected restore status' }
}

function New-ConsoleControlForm {
    param($Name, $Title, $Height)
    $form = [System.Windows.Forms.Form]::new()
    $form.Name = $Name; $form.Text = $Title
    $form.Font = New-ConsoleFont 9.5
    $form.BackColor = Get-ConsoleColor $script:ConsolePalette.Surface
    $form.AutoScaleDimensions = [Drawing.SizeF]::new(96,96); $form.AutoScaleMode = 'Dpi'
    $form.StartPosition = 'CenterParent'; $form.FormBorderStyle = 'FixedDialog'
    $form.ShowInTaskbar = $false; $form.MinimizeBox = $false; $form.MaximizeBox = $false
    $form.AutoScroll = $true; $form.ClientSize = [Drawing.Size]::new(544,$Height)
    $form.Add_Shown({ param($sender,$e) Set-ConsoleWindowWithinScreen $sender })
    return $form
}

function Invoke-ConsoleControlRequest {
    param($Ui, $Endpoint, $Data = $null)
    $s = $Ui.State; $session = $s.Session; $token = $null
    if ($s.Exiting -or [DateTimeOffset]::UtcNow -ge $session.ExpiresAt) { throw 'expired' }
    if ($Endpoint -notin @('info','login')) {
        $auth = $s.ControlSession
        if (-not $auth -or $auth.Token -ceq $session.Token -or $auth.Origin -cne $session.Origin -or $auth.Instance -cne $session.Instance -or
            $auth.Username -cne $session.Username -or [DateTimeOffset]::UtcNow -ge $auth.ExpiresAt) {
            Clear-ConsoleControl $Ui; $s.ControlNotice = '管理授权已失效，请重新验证。'; throw 'expired'
        }
        $token = $auth.Token
    }
    $method = 'GET'; $body = $null
    if ($Data) { $method = 'POST'; $body = [System.Web.Script.Serialization.JavaScriptSerializer]::new().Serialize($Data) }
    # 用独立模态消息循环等待异步请求，禁止重入；超时不自动重发写入。
    $wait = New-ConsoleControlForm 'ControlWait' '学生管理' 86
    $wait.ControlBox = $false
    $wait.Controls.Add((New-ConsoleLabel -Text '正在与已核验的服务器通信…' -Dock Fill -TextAlign MiddleCenter))
    $op = $null; $s.Dialog = $wait
    try {
        $op = Start-ConsoleExchange -Owner $Ui -Kind Control -Method $method -Origin $session.Origin -PathAndQuery ('/api/admin-control/v1/' + $Endpoint) -Body $body -BearerToken $token -Fingerprint $session.Instance -TimeoutMs 8000 -OnComplete {
            param($op) if ($op.Owner.State.Dialog.Visible) { $op.Owner.State.Dialog.Close() }
        }
        if ($op -and -not $op.Completed) { [void]$wait.ShowDialog($Ui.Form) }
        $result = $op.Result
    } finally {
        $s.Dialog = $null; $wait.Dispose(); Stop-ConsoleOperation $op
    }
    if (-not $result.Ok) {
        $status = [int]$result.StatusCode
        if ($Endpoint -eq 'actions' -and ($status -eq 0 -or $status -ge 500)) { Clear-ConsoleControl $Ui }
        if ($status -eq 503 -or ($status -eq 409 -and $result.ErrorCode -eq 'http')) { $s.Reverify = $true; throw 'instance' }
        if ($status -in @(401,409)) { Clear-ConsoleControl $Ui }
        $s.ControlNotice = switch ($status) {
            401 { '管理员密码不正确或会话失效，请重新验证。' }
            403 { '禁止操作该账号，管理员不可管理。' }
            404 { if ($Endpoint -eq 'info') { '服务器未提供学生管理接口，仍可查询。' } else { '账号或接口不存在，请刷新核对。' } }
            409 { switch ($result.ErrorCode) {
                duplicate_username { '用户名已占用（含回收站账号），请换一个名称。' }
                idempotency_conflict { '请求编号冲突，请核对结果，勿重复提交。' }
                default { '账号状态或版本已变化，请刷新后重新核验。' }
            } }
            422 { '请检查用户名、邮箱、密码和原因；原因不可包含敏感信息。' }
            429 { '操作过于频繁，请稍后再试。' }
            default { if ($Endpoint -eq 'actions') { '操作结果不确定，请先核对最新状态，勿重复提交。' } else { '请求失败或超时，请核对服务器连接。' } }
        }
        if ($status -in @(401,409) -or $Endpoint -like 'users/*') { $s.ControlRefresh = $true }
        throw 'control failed'
    }
    if (-not (Test-ConsoleInstanceEcho $result.EchoValues $session.Instance)) { $s.Reverify = $true; throw 'instance' }
    $fields = switch -Wildcard ($Endpoint) { login { 4 } 'users/*' { 6 } default { 0 } }
    try { return ConvertFrom-ConsoleJsonText $result.Text $fields } finally { $result.Clear() }
}

function Confirm-ConsoleAction {
    param($Owner, $Preview)
    return ([System.Windows.Forms.MessageBox]::Show($Owner, $Preview, '确认执行此操作？', 'OKCancel', 'Warning', 'Button2') -eq 'OK')
}

function Update-ConsoleControlFields {
    param($Form)
    $d = $Form.Tag; $c = $Form.Controls
    $edit = $c['ActionBox'].SelectedIndex -eq 0; $reset = $c['ActionBox'].SelectedIndex -eq 1
    $c['UsernameBox'].Enabled = $edit; $c['EmailMode'].Enabled = $edit
    $c['EmailBox'].Enabled = $edit -and $c['EmailMode'].SelectedIndex -eq 1
    if (-not $c['EmailBox'].Enabled) { $c['EmailBox'].Clear() }
    foreach ($name in @('PasswordBox','RepeatBox')) { $c[$name].Enabled = $reset; if (-not $reset) { $c[$name].Clear() } }
    $c['Hint'].Text = switch ($c['ActionBox'].SelectedIndex) {
        0 { '只修改有变化的资料。邮箱留存原值请选择“不变”。' }
        1 { '新密码 8–128 位。清除原密保问题和答案，所有旧网页会话失效。' }
        2 { '启用不恢复旧会话；停用后不能登录。原问卷要求不变。' }
        3 { '仅移入回收站。还原后状态：' + $script:ControlStates[$d.User.status] }
    }
}

function Submit-ConsoleControlForm {
    param($Form)
    $d = $Form.Tag; $c = $Form.Controls; $user = $d.User; $err = $c['ErrorLabel']
    if ($d.Mode -eq 'login') {
        if (-not $c['PasswordBox'].Text) { $err.Text = '请输入当前管理员的密码。'; return }
        $d.Data = @{ username = $d.Admin; password = $c['PasswordBox'].Text }
        $Form.DialogResult = 'OK'; return
    }
    $reason = $c['ReasonBox'].Text.Trim()
    if (-not $reason -or $reason.Length -gt 120 -or $reason -match '[@\p{Cc}\p{Cf}\p{Zl}\p{Zp}]|\bBearer\s+') { $err.Text = '请填写 1–120 字原因，不含邮箱、口令或令牌。'; return }
    $action = 'create'
    if ($d.Mode -eq 'manage') { $action = $d.Actions[$c['ActionBox'].SelectedIndex] }
    if ($d.Mode -eq 'trash') {
        $action = 'restore'; $user = $c['TrashGrid'].CurrentRow.Tag
        if (-not $user) { $err.Text = '请先选择要还原的学生。'; return }
    }
    $data = @{ action=$action; request_id=[guid]::NewGuid().ToString('D'); reason=$reason; confirmed=$true }
    $preview = @($script:ControlLabels[$action])
    if ($user) {
        $data.user_id = $user.id; $data.expected_version = $user.version
        $preview += ('学生：{0}  ·  ID {1}  ·  {2}' -f $user.username,$user.id,$script:ControlStates[$user.status])
    }
    if ($action -in @('create','update')) {
        $name = $c['UsernameBox'].Text.Trim()
        if ($name -cnotmatch '\A[A-Za-z0-9_\u4e00-\u9fff]{2,32}\z') { $err.Text = '用户名为 2–32 位汉字、字母、数字或下划线。'; return }
        if (-not $user -or $name -cne $user.username) { $data.username = $name; $preview += ('用户名：' + $name) }
        $email = $c['EmailBox'].Text.Trim()
        if (($action -eq 'create' -and $email) -or ($action -eq 'update' -and $c['EmailMode'].SelectedIndex -eq 1)) {
            if ($email.Length -gt 254 -or $email -notmatch '\A[^@\s\p{Cc}]+@[^@.\s\p{Cc}]+(?:\.[^@.\s\p{Cc}]+)+\z') { $err.Text = '请填写有效邮箱。'; return }
            $data.email = $email; $preview += '邮箱：设置新邮箱（***@***）'
        } elseif ($action -eq 'update' -and $c['EmailMode'].SelectedIndex -eq 2) { $data.email = ''; $preview += '邮箱：清空' }
        if (-not $data.username -and -not $data.ContainsKey('email')) { $err.Text = '请修改用户名或选择邮箱处理方式。'; return }
    }
    if ($action -in @('create','reset_password')) {
        $pwdText = $c['PasswordBox'].Text
        if ($pwdText.Length -lt 8 -or $pwdText.Length -gt 128 -or -not [string]::Equals($pwdText,$c['RepeatBox'].Text,[StringComparison]::Ordinal)) { $err.Text = '密码须为 8–128 位，两次输入必须完全相同。'; return }
        if ($reason.Contains($pwdText)) { $err.Text = '原因不可包含密码。'; return }
        $data.password = $pwdText
    }
    $preview += switch ($action) {
        create { '新增普通学生，直接开通，免分享和问卷。' }
        reset_password { '清除原密保问题和答案，所有旧网页会话失效。' }
        delete { '移入回收站，旧会话失效。还原后状态：' + $script:ControlStates[$user.status] }
        restore { '还原后状态：' + $script:ControlStates[$user.restore_status] + '，不恢复旧会话。' }
        disable { '停用后无法登录，旧会话失效。' }
        enable { '重新启用，不恢复旧会话，原问卷要求不变。' }
        update { '修改后所有旧网页会话失效。' }
    }
    $preview += ('原因：' + $reason)
    if (Confirm-ConsoleAction -Owner $Form -Preview ($preview -join "`r`n")) { $d.Data = $data; $Form.DialogResult = 'OK' }
}

function Show-ConsoleControlForm {
    param($Ui, $Mode, $User, $Trash)
    $title = @{ login='验证管理员身份'; create='新增账号'; manage='管理选中'; trash='回收站' }[$Mode]
    $height = @{ login=214; create=386; manage=474; trash=448 }[$Mode]
    $formName = @{ login='ControlLogin'; create='ControlEdit'; manage='ControlEdit'; trash='ControlTrash' }[$Mode]
    $form = New-ConsoleControlForm $formName $title $height
    $d = @{ Mode=$Mode; User=$User; Admin=$Ui.State.Session.Username; Delta=0; Data=$null }
    $form.Tag = $d; $Ui.State.Dialog = $form
    function Add-Field($name,$ctrl,$x,$y,$w,$h) {
        $ctrl.Name = $name; $ctrl.SetBounds($x,$y,$w,$h); $form.Controls.Add($ctrl)
    }
    function Add-Input($name,$caption,$y,$ctrl) {
        Add-Field ($name+'Label') (New-ConsoleLabel $caption) 24 $y 96 32
        Add-Field $name $ctrl 126 $y 394 32
    }
    try {
        $heading = switch ($Mode) {
            login { '管理员：' + $d.Admin + '   ·   本次授权最长 10 分钟' }
            create { '普通学生   ·   直接开通，无需分享和问卷' }
            manage { '{0}   ·   ID {1}   ·   {2}   ·   邮箱：{3}' -f $User.username,$User.id,$script:ControlStates[$User.status],$(if ($User.email_masked) { $User.email_masked } else { '无' }) }
            trash { '已删除学生   ·   第 {0} 页   ·   共 {1} 条' -f $Trash.page,$Trash.total }
        }
        Add-Field 'Heading' (New-ConsoleLabel $heading (New-ConsoleFont 10 $true) $script:ConsolePalette.TealDark) 24 4 496 52
        $y = 62
        if ($Mode -eq 'login') {
            Add-Input 'PasswordBox' '本人密码' $y (New-ConsoleTextBox -Password $true -MaxLength 512)
        } elseif ($Mode -eq 'trash') {
            $grid = [System.Windows.Forms.DataGridView]::new()
            $grid.ReadOnly=$true; $grid.AllowUserToAddRows=$false; $grid.AllowUserToDeleteRows=$false; $grid.MultiSelect=$false
            $grid.RowHeadersVisible=$false; $grid.SelectionMode='FullRowSelect'; $grid.AutoSizeColumnsMode='Fill'
            $grid.BackgroundColor=$form.BackColor; $grid.ClipboardCopyMode='Disable'; $grid.RowTemplate.Height=28
            foreach ($col in @('ID','用户名','邮箱','还原后')) { [void]$grid.Columns.Add($col,$col) }
            $grid.Columns[0].FillWeight=54; $grid.Columns[1].FillWeight=146
            foreach ($item in $Trash.items) {
                $idx = $grid.Rows.Add([object[]]@($item.id,$item.username,$item.email_masked,$script:ControlStates[$item.restore_status]))
                $grid.Rows[$idx].Tag = $item
            }
            Add-Field 'TrashGrid' $grid 24 60 496 180
            $prev = New-ConsoleButton '上一页'; $next = New-ConsoleButton '下一页'
            $prev.Enabled = $Trash.page -gt 1; $next.Enabled = $Trash.page * 50 -lt $Trash.total
            $prev.Add_Click({ param($sender,$e) $sender.Parent.Tag.Delta = -1; $sender.Parent.DialogResult='Retry' })
            $next.Add_Click({ param($sender,$e) $sender.Parent.Tag.Delta = 1; $sender.Parent.DialogResult='Retry' })
            Add-Field 'PrevButton' $prev 24 248 96 34; Add-Field 'NextButton' $next 130 248 96 34
            $y = 292
        } else {
            if ($Mode -eq 'manage') {
                $toggle = if ($User.status -eq 'active') { 'disable' } else { 'enable' }
                $d.Actions = @('update','reset_password',$toggle,'delete')
                Add-Input 'ActionBox' '操作' $y (New-ConsoleComboBox ($d.Actions | ForEach-Object { $script:ControlLabels[$_] }))
                $y += 44
            }
            Add-Input 'UsernameBox' '用户名' $y (New-ConsoleTextBox -MaxLength 32); $y += 44
            if ($Mode -eq 'manage') {
                $form.Controls['UsernameBox'].Text = $User.username
                Add-Input 'EmailMode' '邮箱处理' $y (New-ConsoleComboBox @('不变','修改','清空')); $y += 44
            }
            Add-Input 'EmailBox' '新邮箱' $y (New-ConsoleTextBox -MaxLength 254); $y += 44
            Add-Input 'PasswordBox' '新密码' $y (New-ConsoleTextBox -Password $true); $y += 44
            Add-Input 'RepeatBox' '重复密码' $y (New-ConsoleTextBox -Password $true); $y += 44
        }
        if ($Mode -ne 'login') { Add-Input 'ReasonBox' '操作原因 *' $y (New-ConsoleTextBox -MaxLength 120) }
        $hint = switch ($Mode) {
            login { '请再次输入当前管理员密码。不会保存密码或令牌。' }
            trash { '选中学生可还原至删除前状态，旧会话不会恢复。' }
            default { '邮箱选填，密码 8–128 位。原因必填，不得包含密码、邮箱或令牌。' }
        }
        Add-Field 'Hint' (New-ConsoleLabel $hint (New-ConsoleFont 9) $script:ConsolePalette.Muted) 24 ($y+36) 496 30
        Add-Field 'ErrorLabel' (New-ConsoleLabel '' (New-ConsoleFont 9) $script:ConsolePalette.Error) 24 ($y+66) 496 28
        if ($Mode -eq 'manage') {
            foreach ($name in @('ActionBox','EmailMode')) { $form.Controls[$name].Add_SelectedIndexChanged({ param($sender,$e) Update-ConsoleControlFields $sender.Parent }) }
            Update-ConsoleControlFields $form
        }
        $submit = New-ConsoleButton $(if ($Mode -eq 'login') { '验证' } else { '预览操作' }) Primary 112 36 $true
        $submit.Add_Click({ param($sender,$e) Submit-ConsoleControlForm $sender.Parent })
        if ($Mode -eq 'trash') { $submit.Enabled = $grid.Rows.Count -gt 0 }
        Add-Field 'SubmitButton' $submit 408 ($height-50) 112 36
        $cancel = New-ConsoleButton '取消'; $cancel.DialogResult='Cancel'; $form.CancelButton=$cancel
        Add-Field 'CancelButton' $cancel 300 ($height-50) 96 36
        $answer = $form.ShowDialog($Ui.Form)
        if ($answer -eq 'OK') { return $d.Data }
        if ($answer -eq 'Retry') { return $d.Delta }
    } finally {
        $Ui.State.Dialog=$null; $form.Tag=$null
        foreach ($box in $form.Controls) { if ($box -is [System.Windows.Forms.TextBox]) { $box.Clear() } }
        $form.Dispose()
    }
}

function Invoke-ConsoleControl {
    param($Ui, [ValidateSet('create','manage','trash')]$Mode)
    $s=$Ui.State; $c=$Ui.Controls
    if ($s.Exiting -or $s.ControlBusy -or -not $s.Session) { return }
    if ($s.Loading -or $s.ActiveOperation) { Show-ConsoleDashboardNotice $Ui '请等当前查询结束后再操作。'; return }
    if ($Mode -eq 'manage') {
        $target = $c.Grid.CurrentRow.Tag
        if (-not $target -or -not $c.Grid.CurrentRow.Selected) { Show-ConsoleDashboardNotice $Ui '请先选中一名学生。'; return }
        if ($target.kind -eq 'admin') { Show-ConsoleDashboardNotice $Ui '管理员账号不可管理，请选择普通学生。'; return }
    }
    $ErrorActionPreference = 'Stop'
    $s.ControlBusy = $true; $s.ControlNotice = $null; $s.ControlRefresh = $false; $s.Reverify = $false
    $user=$null; $trash=$null; $data=$null; $login=$null; $submitted=$false
    try {
        if (-not $s.ControlSession -or $s.ControlSession.ExpiresAt -le [DateTimeOffset]::UtcNow) {
            Clear-ConsoleControl $Ui
            $info = Invoke-ConsoleControlRequest $Ui 'info'
            Assert-ConsoleExactKeys $info @('service','version','actions')
            if ($info.service -isnot [string] -or $info.service -cne $script:ConsoleServiceName -or (ConvertTo-ConsoleCount $info.version) -ne 1 -or
                $info.actions -isnot [System.Collections.IList] -or $info.actions.Count -ne 7 -or ($info.actions -join ',') -cne 'create,update,reset_password,disable,enable,delete,restore') { throw 'unsupported' }
            $login = Show-ConsoleControlForm $Ui 'login'
            if (-not $login) { return }
            $reply = Invoke-ConsoleControlRequest $Ui 'login' $login; $login.Clear()
            $auth = ConvertFrom-ConsoleLoginPayload $reply $s.Session.Username
            if ($auth.Token -ceq $s.Session.Token -or $auth.ExpiresAt -gt [DateTimeOffset]::UtcNow.AddMinutes(10)) { throw 'invalid authorization' }
            $s.ControlSession = New-ConsoleSession $s.Session.Origin $auth.Token $auth.Username $auth.ExpiresAt -Fingerprint $s.Session.Instance
            $reply.Clear(); $auth = $null
            $c.ModeLabel.Text = '管理已验证'
        }
        if ($Mode -eq 'manage') {
            $user = Invoke-ConsoleControlRequest $Ui ('users/' + $target.id)
            Assert-ConsoleStudent $user
            if ($user.id -ne $target.id -or $user.username -cne $target.username -or $user.status -eq 'deleted' -or (($user.status -eq 'disabled') -ne ($target.access -eq 'inactive'))) {
                $s.ControlRefresh = $true; $s.ControlNotice = '账号资料已变化，请重新核对并选择。'; return
            }
        }
        $page = 1
        do {
            if ($Mode -eq 'trash') {
                $trash = Invoke-ConsoleControlRequest $Ui ('trash?page=' + $page)
                Assert-ConsoleExactKeys $trash @('page','total','items')
                if ((ConvertTo-ConsoleCount $trash.page) -ne $page -or $trash.items -isnot [System.Collections.IList] -or $trash.items.Count -gt 50 -or $trash.items.Count -gt (ConvertTo-ConsoleCount $trash.total)) { throw 'invalid trash' }
                foreach ($item in $trash.items) { Assert-ConsoleStudent $item; if ($item.status -ne 'deleted') { throw 'invalid trash item' } }
            }
            $data = Show-ConsoleControlForm $Ui $Mode $user $trash
            if ($data -is [int]) { $page += $data }
        } while ($data -is [int])
        if (-not $data) { return }
        $s.ControlRefresh = $true; $submitted = $true
        $result = Invoke-ConsoleControlRequest $Ui 'actions' $data
        Assert-ConsoleExactKeys $result @('ok','action','request_id','user','replayed')
        Assert-ConsoleStudent $result.user
        if ($result.ok -isnot [bool] -or -not $result.ok -or $result.action -isnot [string] -or $result.action -cne $data.action -or
            $result.request_id -isnot [string] -or $result.request_id -cne $data.request_id -or $result.replayed -isnot [bool] -or
            ($data.user_id -and $result.user.id -ne $data.user_id)) { throw 'unexpected result' }
        $s.ControlNotice = '{0}成功 · {1}  ID {2} · {3}' -f $script:ControlLabels[$data.action],$result.user.username,$result.user.id,$script:ControlStates[$result.user.status]
    } catch {
        if (-not $s.ControlNotice) {
            Clear-ConsoleControl $Ui
            $s.ControlNotice = if ($submitted) { '操作结果不确定，请核对最新状态，勿重复提交。' } else { '管理接口不兼容或响应异常，已停止操作，请重新核验。' }
        }
    } finally {
        if ($data -is [hashtable]) { $data.Clear() }; if ($login) { $login.Clear() }
        $s.ControlBusy = $false
        if ($s.Reverify) {
            Close-ConsoleDashboardUnauthorized $Ui '管理接口实例核验失败，请重新登录核对结果，勿重复提交。' Reverify
        } elseif ($s.ControlRefresh) { Start-ConsoleDashboardQuery $Ui $s.Query.Clone() }
        elseif ($s.ControlNotice) { Show-ConsoleDashboardNotice $Ui $s.ControlNotice; $s.ControlNotice = $null }
    }
}

function New-ConsoleDashboardWindow {
    param([Parameter(Mandatory)]$Session)
    $pal = $script:ConsolePalette
    if ($null -eq $Session -or $Session -isnot [hashtable]) { throw '需要有效的管理员会话。' }
    $originCheck = Test-ConsoleServerAddress -Address ([string]$Session['Origin'])
    if (-not $originCheck.Ok -or $originCheck.Origin -cne [string]$Session['Origin']) { throw '管理员会话的服务器地址无效。' }
    $sessionToken = [string]$Session['Token']
    if ($sessionToken -cnotmatch '^[\x21-\x7E]{8,4096}$') { throw '管理员会话令牌无效。' }
    $sessionUser = [string]$Session['Username']
    if ([string]::IsNullOrWhiteSpace($sessionUser) -or $sessionUser -match '[\x00-\x1F\x7F]') { throw '管理员会话用户名无效。' }
    $sessionExpiry = $Session['ExpiresAt']
    if ($sessionExpiry -is [string]) { $sessionExpiry = ConvertFrom-ConsoleIsoTime -Value $sessionExpiry; $Session['ExpiresAt'] = $sessionExpiry }
    if ($sessionExpiry -isnot [DateTimeOffset]) { throw '管理员会话有效期无效。' }
    if (-not (Test-ConsoleFingerprint $Session['Instance'])) { throw '管理员会话缺少数据实例核验信息。' }

    $bodyFont = New-ConsoleFont -Size 9.5
    $headerFont = New-ConsoleFont -Size 9.0 -Bold $true
    $gridFont = New-ConsoleFont -Size 9.0
    $gridBoldFont = New-ConsoleFont -Size 9.0 -Bold $true

    $form = [System.Windows.Forms.Form]::new()
    $form.Text = '高数 AI · 在线账号管理'
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.WindowState = [System.Windows.Forms.FormWindowState]::Maximized
    $form.ClientSize = [System.Drawing.Size]::new(1320, 820)
    $form.MinimumSize = [System.Drawing.Size]::new(420, 300)
    $form.BackColor = Get-ConsoleColor $pal.Bg
    $form.Font = $bodyFont
    $form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::Dpi
    $form.AutoScaleDimensions = [System.Drawing.SizeF]::new(96, 96)

    $root = [System.Windows.Forms.TableLayoutPanel]::new()
    $root.Dock = [System.Windows.Forms.DockStyle]::Fill
    $root.ColumnCount = 1; $root.RowCount = 3
    $root.BackColor = Get-ConsoleColor $pal.Bg
    [void]$root.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$root.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $form.Controls.Add($root)

    # 顶栏
    $header = [System.Windows.Forms.TableLayoutPanel]::new()
    $header.Dock = [System.Windows.Forms.DockStyle]::Fill
    $header.AutoSize = $true
    $header.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $header.ColumnCount = 2; $header.RowCount = 1
    $header.BackColor = Get-ConsoleColor $pal.Navy
    $header.Padding = [System.Windows.Forms.Padding]::new(22, 8, 22, 8)
    $header.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$header.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$header.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$header.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $root.Controls.Add($header, 0, 0)

    $brand = [System.Windows.Forms.TableLayoutPanel]::new()
    $brand.Dock = [System.Windows.Forms.DockStyle]::Fill
    $brand.AutoSize = $true
    $brand.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $brand.ColumnCount = 1; $brand.RowCount = 2
    $brand.BackColor = Get-ConsoleColor $pal.Navy
    $brand.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$brand.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$brand.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$brand.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $header.Controls.Add($brand, 0, 0)
    $hdrTitle = New-ConsoleLabel -Text '高数 AI · 在线账号管理' -Font (New-ConsoleFont -Size 15.5 -Bold $true) -ForeColor '#FFFFFF' -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $brand.Controls.Add($hdrTitle, 0, 0)
    $infoFlow = [System.Windows.Forms.FlowLayoutPanel]::new()
    $infoFlow.Dock = [System.Windows.Forms.DockStyle]::Fill
    $infoFlow.AutoSize = $true
    $infoFlow.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $infoFlow.WrapContents = $false
    $infoFlow.FlowDirection = [System.Windows.Forms.FlowDirection]::LeftToRight
    $infoFlow.BackColor = Get-ConsoleColor $pal.Navy
    $infoFlow.Margin = [System.Windows.Forms.Padding]::new(0, 2, 0, 0)
    $ServerLabel = New-ConsoleLabel -Text ('服务器：' + $originCheck.Origin) -Font (New-ConsoleFont -Size 9) -ForeColor $pal.HeaderText -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $sepDot = New-ConsoleLabel -Text '·' -Font (New-ConsoleFont -Size 9) -ForeColor '#6D97AC' -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(8, 0, 8, 0))
    $InstanceLabel = New-ConsoleLabel -Text '数据实例已核验' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.HeaderText -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $ModeLabel = New-ConsoleLabel -Text '查询模式' -Font (New-ConsoleFont -Size 9 -Bold $true) -ForeColor $pal.HeaderAccent -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(8, 0, 8, 0))
    $UserLabel = New-ConsoleLabel -Text ('管理员：' + (ConvertTo-ConsoleDisplayText -Text $sessionUser -MaxLength 32)) -Font (New-ConsoleFont -Size 9) -ForeColor $pal.HeaderAccent -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $infoFlow.Controls.Add($ServerLabel)
    $infoFlow.Controls.Add($sepDot)
    $infoFlow.Controls.Add($InstanceLabel)
    $infoFlow.Controls.Add($sepDot)
    $infoFlow.Controls.Add($ModeLabel)
    $infoFlow.Controls.Add($sepDot)
    $infoFlow.Controls.Add($UserLabel)
    $brand.Controls.Add($infoFlow, 0, 1)

    $headerActions = [System.Windows.Forms.FlowLayoutPanel]::new()
    $headerActions.AutoSize = $true
    $headerActions.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $headerActions.WrapContents = $false
    $headerActions.FlowDirection = [System.Windows.Forms.FlowDirection]::RightToLeft
    $headerActions.BackColor = Get-ConsoleColor $pal.Navy
    $headerActions.Margin = [System.Windows.Forms.Padding]::new(12, 0, 0, 0)
    $headerActions.Anchor = [System.Windows.Forms.AnchorStyles]::Right
    $LogoutButton = New-ConsoleButton -Text '退出登录' -Style Ghost -Width 92 -Height 34
    $LogoutButton.Margin = [System.Windows.Forms.Padding]::new(6, 0, 0, 0)
    $HelpButton = New-ConsoleButton -Text '使用帮助' -Style Ghost -Width 92 -Height 34
    $HelpButton.Margin = [System.Windows.Forms.Padding]::Empty
    $headerActions.Controls.Add($LogoutButton)
    $headerActions.Controls.Add($HelpButton)
    $header.Controls.Add($headerActions, 1, 0)

    # 底部说明
    $footer = [System.Windows.Forms.Panel]::new()
    $footer.Dock = [System.Windows.Forms.DockStyle]::Fill
    $footer.Height = 32
    $footer.BackColor = Get-ConsoleColor '#E8F1F6'
    $footer.Margin = [System.Windows.Forms.Padding]::Empty
    $footerLabel = New-ConsoleLabel -Text '有效网页会话仅表示未失效、未撤销的网页登录，不代表此刻在线 · 管理员不可修改 · 不保存凭据、不写日志、不导出' -Font (New-ConsoleFont -Size 8.6) -ForeColor $pal.Muted -BackColor '#E8F1F6' -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Padding ([System.Windows.Forms.Padding]::new(22, 0, 22, 0))
    $footer.Controls.Add($footerLabel)
    $root.Controls.Add($footer, 0, 2)

    # 主滚动区
    $bodyScroll = [System.Windows.Forms.Panel]::new()
    $bodyScroll.Dock = [System.Windows.Forms.DockStyle]::Fill
    $bodyScroll.AutoScroll = $true
    $bodyScroll.BackColor = Get-ConsoleColor $pal.Bg
    $bodyScroll.Margin = [System.Windows.Forms.Padding]::Empty
    $root.Controls.Add($bodyScroll, 0, 1)

    $body = [System.Windows.Forms.TableLayoutPanel]::new()
    $body.Location = [System.Drawing.Point]::new(0, 0)
    $body.Size = [System.Drawing.Size]::new(1200, 600)
    $body.ColumnCount = 1; $body.RowCount = 5
    $body.BackColor = Get-ConsoleColor $pal.Bg
    $body.Padding = [System.Windows.Forms.Padding]::new(20, 14, 20, 10)
    $body.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$body.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    $bodyScroll.Controls.Add($body)

    # 全局汇总卡片
    $summaryTable = [System.Windows.Forms.TableLayoutPanel]::new()
    $summaryTable.Dock = [System.Windows.Forms.DockStyle]::Fill
    $summaryTable.AutoSize = $true
    $summaryTable.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $summaryTable.ColumnCount = 6; $summaryTable.RowCount = 1
    $summaryTable.BackColor = Get-ConsoleColor $pal.Bg
    $summaryTable.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 8)
    [void]$summaryTable.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    for ($i = 0; $i -lt 6; $i++) { [void]$summaryTable.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 16.6666667)) }
    $body.Controls.Add($summaryTable, 0, 0)
    $summaryLabels = @{}
    $cardSpecs = @(
        @{ Caption = '注册总数（含管理员）'; Keys = @('Total'); Color = $pal.Ink; Size = 18.0 },
        @{ Caption = '管理员'; Keys = @('Admins'); Color = $pal.TealDark; Size = 18.0 },
        @{ Caption = '可使用'; Keys = @('Ready'); Color = $pal.TealDark; Size = 18.0 },
        @{ Caption = '待问卷'; Keys = @('Pending'); Color = $pal.Amber; Size = 18.0 },
        @{ Caption = '学生账号'; Keys = @('Students'); Color = $pal.TealDark; Size = 18.0 },
        @{ Caption = '有效网页会话 · 非实时'; Keys = @('ValidSessions'); Color = $pal.TealDark; Size = 18.0 }
    )
    for ($ci = 0; $ci -lt $cardSpecs.Count; $ci++) {
        $spec = $cardSpecs[$ci]
        $cardOuter = [System.Windows.Forms.Panel]::new()
        $cardOuter.Dock = [System.Windows.Forms.DockStyle]::Fill
        $cardOuter.Height = 82
        $cardOuter.BackColor = Get-ConsoleColor $pal.Line
        $cardOuter.Padding = [System.Windows.Forms.Padding]::new(1)
        $cardOuter.Margin = [System.Windows.Forms.Padding]::new(4, 0, 4, 0)
        $cardInner = [System.Windows.Forms.TableLayoutPanel]::new()
        $cardInner.Dock = [System.Windows.Forms.DockStyle]::Fill
        $cardInner.ColumnCount = 1; $cardInner.RowCount = 2
        $cardInner.BackColor = Get-ConsoleColor $pal.Surface
        $cardInner.Padding = [System.Windows.Forms.Padding]::new(12, 7, 12, 6)
        $cardInner.Margin = [System.Windows.Forms.Padding]::Empty
        [void]$cardInner.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
        [void]$cardInner.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
        [void]$cardInner.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
        $cardOuter.Controls.Add($cardInner)
        $caption = New-ConsoleLabel -Text $spec.Caption -Font (New-ConsoleFont -Size 8.5) -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $false -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Margin ([System.Windows.Forms.Padding]::Empty)
        $caption.Height = 21
        $cardInner.Controls.Add($caption, 0, 0)
        if ($spec.Keys.Count -eq 1) {
            $valueLabel = New-ConsoleLabel -Text '—' -Font (New-ConsoleFont -Size $spec.Size -Bold $true) -ForeColor $spec.Color -BackColor $pal.Surface -AutoSize $false -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Margin ([System.Windows.Forms.Padding]::Empty)
            $cardInner.Controls.Add($valueLabel, 0, 1)
            $summaryLabels[$spec.Keys[0]] = $valueLabel
        } else {
            $valueFlow = [System.Windows.Forms.FlowLayoutPanel]::new()
            $valueFlow.Dock = [System.Windows.Forms.DockStyle]::Fill
            $valueFlow.WrapContents = $false
            $valueFlow.FlowDirection = [System.Windows.Forms.FlowDirection]::LeftToRight
            $valueFlow.BackColor = Get-ConsoleColor $pal.Surface
            $valueFlow.Margin = [System.Windows.Forms.Padding]::Empty
            $valueFlow.Padding = [System.Windows.Forms.Padding]::Empty
            $expiredLabel = New-ConsoleLabel -Text '—' -Font (New-ConsoleFont -Size $spec.Size -Bold $true) -ForeColor $pal.Error -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 4, 0, 0))
            $slashLabel = New-ConsoleLabel -Text '/' -Font (New-ConsoleFont -Size 10) -ForeColor $pal.Soft -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(5, 7, 5, 0))
            $inactiveLabel = New-ConsoleLabel -Text '—' -Font (New-ConsoleFont -Size $spec.Size -Bold $true) -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 4, 0, 0))
            $valueFlow.Controls.Add($expiredLabel)
            $valueFlow.Controls.Add($slashLabel)
            $valueFlow.Controls.Add($inactiveLabel)
            $cardInner.Controls.Add($valueFlow, 0, 1)
            $summaryLabels['Expired'] = $expiredLabel
            $summaryLabels['Inactive'] = $inactiveLabel
        }
        $summaryTable.Controls.Add($cardOuter, $ci, 0)
    }

    # 搜索与筛选栏
    $filterBorder = [System.Windows.Forms.TableLayoutPanel]::new()
    $filterBorder.Dock = [System.Windows.Forms.DockStyle]::Fill
    $filterBorder.AutoSize = $false
    $filterBorder.Height = 50
    $filterBorder.ColumnCount = 1; $filterBorder.RowCount = 1
    $filterBorder.BackColor = Get-ConsoleColor $pal.Line
    $filterBorder.Padding = [System.Windows.Forms.Padding]::new(1)
    $filterBorder.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 8)
    [void]$filterBorder.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$filterBorder.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $body.Controls.Add($filterBorder, 0, 1)
    $filters = [System.Windows.Forms.FlowLayoutPanel]::new()
    $filters.Dock = [System.Windows.Forms.DockStyle]::Fill
    $filters.AutoSize = $false
    $filters.WrapContents = $true
    $filters.FlowDirection = [System.Windows.Forms.FlowDirection]::LeftToRight
    $filters.BackColor = Get-ConsoleColor $pal.Surface
    $filters.Padding = [System.Windows.Forms.Padding]::new(11, 7, 11, 7)
    $filters.Margin = [System.Windows.Forms.Padding]::Empty
    $filterBorder.Controls.Add($filters, 0, 0)
    $filterLabelFont = New-ConsoleFont -Size 9
    $lblSearch = New-ConsoleLabel -Text '账号名或编号' -Font $filterLabelFont -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 8, 4, 0))
    $filters.Controls.Add($lblSearch)
    $SearchBox = New-ConsoleTextBox -Height 30 -MaxLength 64 -FontSize 9.5
    $SearchBox.Width = 150; $SearchBox.Margin = [System.Windows.Forms.Padding]::new(0, 2, 4, 2)
    $filters.Controls.Add($SearchBox)
    $QueryButton = New-ConsoleButton -Text '查询' -Style Primary -Width 60 -Height 30 -Bold $true
    $QueryButton.Margin = [System.Windows.Forms.Padding]::new(0, 2, 4, 2)
    $filters.Controls.Add($QueryButton)
    $ClearButton = New-ConsoleButton -Text '清空' -Style Secondary -Width 58 -Height 30
    $ClearButton.Margin = [System.Windows.Forms.Padding]::new(0, 2, 4, 2)
    $filters.Controls.Add($ClearButton)
    $filterSpacer = [System.Windows.Forms.Panel]::new()
    $filterSpacer.Width = 12; $filterSpacer.Height = 4; $filterSpacer.BackColor = Get-ConsoleColor $pal.Surface; $filterSpacer.Margin = [System.Windows.Forms.Padding]::Empty
    $filters.Controls.Add($filterSpacer)
    $lblKind = New-ConsoleLabel -Text '类型' -Font $filterLabelFont -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 7, 4, 0))
    $filters.Controls.Add($lblKind)
    $KindFilter = New-ConsoleComboBox -Items $script:ConsoleKindLabels -Width 82
    $KindFilter.Margin = [System.Windows.Forms.Padding]::new(0, 4, 4, 0)
    $filters.Controls.Add($KindFilter)
    $lblAccess = New-ConsoleLabel -Text '使用状态' -Font $filterLabelFont -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 7, 4, 0))
    $filters.Controls.Add($lblAccess)
    $AccessFilter = New-ConsoleComboBox -Items $script:ConsoleAccessFilterLabels -Width 84
    $AccessFilter.Margin = [System.Windows.Forms.Padding]::new(0, 4, 4, 0)
    $filters.Controls.Add($AccessFilter)
    $lblSession = New-ConsoleLabel -Text '网页会话' -Font $filterLabelFont -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(0, 7, 4, 0))
    $filters.Controls.Add($lblSession)
    $SessionFilter = New-ConsoleComboBox -Items $script:ConsoleSessionLabels -Width 68
    $SessionFilter.Margin = [System.Windows.Forms.Padding]::new(0, 4, 4, 0)
    $filters.Controls.Add($SessionFilter)
    $AutoRefreshCheck = [System.Windows.Forms.CheckBox]::new()
    $AutoRefreshCheck.Text = '每 30 秒自动刷新'
    $AutoRefreshCheck.AutoSize = $true
    $AutoRefreshCheck.Font = $filterLabelFont
    $AutoRefreshCheck.ForeColor = Get-ConsoleColor $pal.Ink
    $AutoRefreshCheck.BackColor = Get-ConsoleColor $pal.Surface
    $AutoRefreshCheck.UseMnemonic = $false
    $AutoRefreshCheck.Margin = [System.Windows.Forms.Padding]::new(8, 6, 4, 0)
    $filters.Controls.Add($AutoRefreshCheck)
    $RefreshButton = New-ConsoleButton -Text '立即刷新' -Style Secondary -Width 80 -Height 30
    $RefreshButton.Margin = [System.Windows.Forms.Padding]::new(0, 2, 0, 2)
    $filters.Controls.Add($RefreshButton)
    $CreateButton = New-ConsoleButton '新增账号' Primary 92 30 $true
    $ManageButton = New-ConsoleButton '管理选中' Primary 92 30 $true
    $TrashButton = New-ConsoleButton '回收站' Secondary 80 30
    # 三个管理入口作为一组换行，避免窄屏下回收站单独落在下一行。
    $actions = [System.Windows.Forms.FlowLayoutPanel]::new()
    $actions.WrapContents = $false; $actions.Margin = [System.Windows.Forms.Padding]::Empty
    $actions.Size = [Drawing.Size]::new(288,34)
    $filters.Controls.Add($actions)
    foreach ($button in @($CreateButton, $ManageButton, $TrashButton)) {
        $button.Margin = [System.Windows.Forms.Padding]::new(8, 2, 0, 2)
        $actions.Controls.Add($button)
    }

    # 匹配总数、翻页、服务端更新时刻
    $statusStrip = [System.Windows.Forms.TableLayoutPanel]::new()
    $statusStrip.Dock = [System.Windows.Forms.DockStyle]::Fill
    $statusStrip.AutoSize = $true
    $statusStrip.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $statusStrip.ColumnCount = 3; $statusStrip.RowCount = 2
    $statusStrip.BackColor = Get-ConsoleColor $pal.Bg
    $statusStrip.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 6)
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$statusStrip.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$statusStrip.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $body.Controls.Add($statusStrip, 0, 2)
    $TotalLabel = New-ConsoleLabel -Text '匹配总数：—' -Font (New-ConsoleFont -Size 9.5 -Bold $true) -ForeColor $pal.Ink -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $TotalLabel.Anchor = [System.Windows.Forms.AnchorStyles]::Left
    $statusStrip.Controls.Add($TotalLabel, 0, 0)
    $pagerFlow = [System.Windows.Forms.FlowLayoutPanel]::new()
    $pagerFlow.AutoSize = $true; $pagerFlow.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $pagerFlow.WrapContents = $false; $pagerFlow.FlowDirection = [System.Windows.Forms.FlowDirection]::LeftToRight
    $pagerFlow.BackColor = Get-ConsoleColor $pal.Bg; $pagerFlow.Margin = [System.Windows.Forms.Padding]::new(14, 0, 8, 0)
    $pagerFlow.Anchor = [System.Windows.Forms.AnchorStyles]::Left
    $statusStrip.Controls.Add($pagerFlow, 1, 0)
    $PrevButton = New-ConsoleButton -Text '上一页' -Style Secondary -Width 72 -Height 28
    $PrevButton.Margin = [System.Windows.Forms.Padding]::Empty
    $pagerFlow.Controls.Add($PrevButton)
    $PageLabel = New-ConsoleLabel -Text '第 — / — 页' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Ink -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::new(8, 6, 8, 0))
    $pagerFlow.Controls.Add($PageLabel)
    $NextButton = New-ConsoleButton -Text '下一页' -Style Secondary -Width 72 -Height 28
    $NextButton.Margin = [System.Windows.Forms.Padding]::Empty
    $pagerFlow.Controls.Add($NextButton)
    $AsOfLabel = New-ConsoleLabel -Text '服务端更新：—' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $AsOfLabel.Anchor = [System.Windows.Forms.AnchorStyles]::Right
    $statusStrip.Controls.Add($AsOfLabel, 2, 0)
    $StudentHintLabel = New-ConsoleLabel -Text '' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.TealDark -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 4, 0, 0))
    $StudentHintLabel.Visible = $false
    $statusStrip.Controls.Add($StudentHintLabel, 0, 1)
    $statusStrip.SetColumnSpan($StudentHintLabel, 3)

    # 提示条
    $noticePanel = [System.Windows.Forms.Panel]::new()
    $noticePanel.Dock = [System.Windows.Forms.DockStyle]::Fill
    $noticePanel.Height = 34
    $noticePanel.BackColor = Get-ConsoleColor $pal.AmberBg
    $noticePanel.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 6)
    $noticePanel.Visible = $false
    $NoticeLabel = New-ConsoleLabel -Text '' -Font (New-ConsoleFont -Size 9) -ForeColor '#8A4B08' -BackColor $pal.AmberBg -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Padding ([System.Windows.Forms.Padding]::new(10, 0, 10, 0))
    $noticePanel.Controls.Add($NoticeLabel)
    $body.Controls.Add($noticePanel, 0, 3)
    $NoticePanel = $noticePanel

    # 表格与详情
    $gridHost = [System.Windows.Forms.TableLayoutPanel]::new()
    $gridHost.Dock = [System.Windows.Forms.DockStyle]::Fill
    $gridHost.ColumnCount = 1; $gridHost.RowCount = 2
    $gridHost.BackColor = Get-ConsoleColor $pal.Bg
    $gridHost.Margin = [System.Windows.Forms.Padding]::Empty
    [void]$gridHost.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$gridHost.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$gridHost.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    $body.Controls.Add($gridHost, 0, 4)

    $gridBorder = [System.Windows.Forms.Panel]::new()
    $gridBorder.Dock = [System.Windows.Forms.DockStyle]::Fill
    $gridBorder.BackColor = Get-ConsoleColor $pal.Line
    $gridBorder.Padding = [System.Windows.Forms.Padding]::new(1)
    $gridBorder.Margin = [System.Windows.Forms.Padding]::Empty
    $gridInner = [System.Windows.Forms.Panel]::new()
    $gridInner.Dock = [System.Windows.Forms.DockStyle]::Fill
    $gridInner.BackColor = Get-ConsoleColor $pal.Surface
    $gridInner.Margin = [System.Windows.Forms.Padding]::Empty
    $gridBorder.Controls.Add($gridInner)
    $gridHost.Controls.Add($gridBorder, 0, 0)
    $GridContainer = $gridBorder

    $grid = [System.Windows.Forms.DataGridView]::new()
    $grid.Dock = [System.Windows.Forms.DockStyle]::Fill
    $grid.BackgroundColor = Get-ConsoleColor $pal.Surface
    $grid.BorderStyle = [System.Windows.Forms.BorderStyle]::None
    $grid.CellBorderStyle = [System.Windows.Forms.DataGridViewCellBorderStyle]::SingleHorizontal
    $grid.GridColor = Get-ConsoleColor '#E8EFF4'
    $grid.RowHeadersVisible = $false
    $grid.AllowUserToAddRows = $false
    $grid.AllowUserToDeleteRows = $false
    $grid.AllowUserToResizeRows = $false
    $grid.AllowUserToResizeColumns = $false
    $grid.AllowUserToOrderColumns = $false
    $grid.ReadOnly = $true
    $grid.MultiSelect = $false
    $grid.SelectionMode = [System.Windows.Forms.DataGridViewSelectionMode]::FullRowSelect
    $grid.AutoSizeColumnsMode = [System.Windows.Forms.DataGridViewAutoSizeColumnsMode]::None
    $grid.AutoSizeRowsMode = [System.Windows.Forms.DataGridViewAutoSizeRowsMode]::None
    $grid.EnableHeadersVisualStyles = $false
    $grid.ColumnHeadersHeightSizeMode = [System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode]::DisableResizing
    $grid.ColumnHeadersHeight = 38
    $grid.RowTemplate.Height = 34
    $grid.ScrollBars = [System.Windows.Forms.ScrollBars]::Both
    $grid.ClipboardCopyMode = [System.Windows.Forms.DataGridViewClipboardCopyMode]::Disable
    $grid.ShowCellToolTips = $true
    $grid.StandardTab = $true
    $grid.Font = $gridFont

    $hdrStyle = [System.Windows.Forms.DataGridViewCellStyle]::new()
    $hdrStyle.BackColor = Get-ConsoleColor '#12324A'
    $hdrStyle.ForeColor = Get-ConsoleColor '#FFFFFF'
    $hdrStyle.SelectionBackColor = Get-ConsoleColor '#12324A'
    $hdrStyle.SelectionForeColor = Get-ConsoleColor '#FFFFFF'
    $hdrStyle.Font = $headerFont
    $hdrStyle.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
    $hdrStyle.Padding = [System.Windows.Forms.Padding]::new(8, 0, 6, 0)
    $grid.ColumnHeadersDefaultCellStyle = $hdrStyle

    $cellStyle = [System.Windows.Forms.DataGridViewCellStyle]::new()
    $cellStyle.BackColor = Get-ConsoleColor $pal.Surface
    $cellStyle.ForeColor = Get-ConsoleColor $pal.Ink
    $cellStyle.SelectionBackColor = Get-ConsoleColor $pal.Selection
    $cellStyle.SelectionForeColor = Get-ConsoleColor $pal.Ink
    $cellStyle.Font = $gridFont
    $cellStyle.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
    $cellStyle.Padding = [System.Windows.Forms.Padding]::new(8, 0, 6, 0)
    $cellStyle.WrapMode = [System.Windows.Forms.DataGridViewTriState]::False
    $cellStyle.NullValue = '—'
    $grid.DefaultCellStyle = $cellStyle
    $altStyle = [System.Windows.Forms.DataGridViewCellStyle]::new()
    $altStyle.BackColor = Get-ConsoleColor $pal.RowAlt
    $grid.AlternatingRowsDefaultCellStyle = $altStyle

    $colName = [System.Windows.Forms.DataGridViewTextBoxColumn]::new()
    $colName.Name = 'colName'; $colName.HeaderText = '姓名 / 账号名'
    $colName.AutoSizeMode = [System.Windows.Forms.DataGridViewAutoSizeColumnMode]::Fill
    $colName.MinimumWidth = 130; $colName.FillWeight = 100
    $colName.SortMode = [System.Windows.Forms.DataGridViewColumnSortMode]::NotSortable
    $colName.Resizable = [System.Windows.Forms.DataGridViewTriState]::False
    $colName.DefaultCellStyle.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
    $colName.HeaderCell.Style.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
    [void]$grid.Columns.Add($colName)
    $colSpecs = @(
        @{ Name = 'colId'; Header = 'ID'; Width = 52; Align = 'MiddleCenter' },
        @{ Name = 'colKind'; Header = '身份类型'; Width = 78; Align = 'MiddleCenter' },
        @{ Name = 'colAccess'; Header = '使用状态'; Width = 82; Align = 'MiddleCenter' },
        @{ Name = 'colCreated'; Header = '注册时间'; Width = 136; Align = 'MiddleLeft' },
        @{ Name = 'colLast'; Header = '最近网页登录'; Width = 136; Align = 'MiddleLeft' },
        @{ Name = 'colExpiry'; Header = '历史到期'; Width = 124; Align = 'MiddleLeft' },
        @{ Name = 'colProgress'; Header = '问卷及转发进度'; Width = 232; Align = 'MiddleLeft' },
        @{ Name = 'colSession'; Header = '有效网页会话'; Width = 112; Align = 'MiddleCenter' }
    )
    foreach ($spec in $colSpecs) {
        $column = [System.Windows.Forms.DataGridViewTextBoxColumn]::new()
        $column.Name = $spec.Name; $column.HeaderText = $spec.Header
        $column.AutoSizeMode = [System.Windows.Forms.DataGridViewAutoSizeColumnMode]::None
        $column.Width = [int]$spec.Width
        $column.SortMode = [System.Windows.Forms.DataGridViewColumnSortMode]::NotSortable
        $column.Resizable = [System.Windows.Forms.DataGridViewTriState]::False
        if ($spec.Align -eq 'MiddleCenter') {
            $column.DefaultCellStyle.Alignment = [System.Drawing.ContentAlignment]::MiddleCenter
            $column.DefaultCellStyle.Padding = [System.Windows.Forms.Padding]::new(2, 0, 2, 0)
            $column.HeaderCell.Style.Alignment = [System.Drawing.ContentAlignment]::MiddleCenter
            $column.HeaderCell.Style.Padding = [System.Windows.Forms.Padding]::new(2, 0, 2, 0)
        } else {
            $column.DefaultCellStyle.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
            $column.HeaderCell.Style.Alignment = [System.Drawing.ContentAlignment]::MiddleLeft
        }
        [void]$grid.Columns.Add($column)
    }
    $gridInner.Controls.Add($grid)
    $StateLabel = New-ConsoleLabel -Text '正在准备账号数据…' -Font (New-ConsoleFont -Size 10) -ForeColor $pal.Muted -BackColor $pal.Surface -Dock ([System.Windows.Forms.DockStyle]::Fill) -AutoSize $false -TextAlign ([System.Drawing.ContentAlignment]::MiddleCenter) -Padding ([System.Windows.Forms.Padding]::new(24, 20, 24, 20))
    $gridInner.Controls.Add($StateLabel)
    $StateLabel.BringToFront()

    $detailPanel = [System.Windows.Forms.Panel]::new()
    $detailPanel.Dock = [System.Windows.Forms.DockStyle]::Fill
    $detailPanel.Height = 32
    $detailPanel.BackColor = Get-ConsoleColor '#E8F1F6'
    $detailPanel.Margin = [System.Windows.Forms.Padding]::new(0, 6, 0, 0)
    $gridHost.Controls.Add($detailPanel, 0, 1)
    $DetailLabel = New-ConsoleLabel -Text '选择一行可查看完整时间（含服务器时区）与进度详情。' -Font (New-ConsoleFont -Size 8.8) -ForeColor $pal.Ink -BackColor '#E8F1F6' -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Padding ([System.Windows.Forms.Padding]::new(10, 0, 10, 0))
    $detailPanel.Controls.Add($DetailLabel)

    $state = @{
        Session = $Session;
        ControlSession = $null; ControlBusy = $false; ControlNotice = $null; Dialog = $null;
        Query = @{ page = 1; page_size = [int]$script:ConsolePageSize; kind = 'all'; access = 'all'; session = 'all'; q = '' };
        Items = @(); Total = 0; Summary = $null; AsOf = $null; AsOfRaw = $null; TotalPages = 1;
        Loading = $false; Populating = $false; SyncingControls = $false; Exiting = $false; AllowClose = $false; Initialized = $false;
        ActiveOperation = $null; AutoTimer = $null; SessionTimer = $null;
        EndReason = $null; NextNotice = ''; NextAddress = $originCheck.Origin; HelpForm = $null
    }
    $ui = @{
        Kind = 'Dashboard'; Form = $form;
        Controls = @{
            ServerLabel = $ServerLabel; UserLabel = $UserLabel; InstanceLabel = $InstanceLabel; ModeLabel = $ModeLabel; StudentHintLabel = $StudentHintLabel; SummaryValues = $summaryLabels;
            SearchBox = $SearchBox; QueryButton = $QueryButton; ClearButton = $ClearButton;
            CreateButton = $CreateButton; ManageButton = $ManageButton; TrashButton = $TrashButton;
            KindFilter = $KindFilter; AccessFilter = $AccessFilter; SessionFilter = $SessionFilter;
            AutoRefreshCheck = $AutoRefreshCheck; RefreshButton = $RefreshButton;
            PrevButton = $PrevButton; NextButton = $NextButton; PageLabel = $PageLabel;
            TotalLabel = $TotalLabel; AsOfLabel = $AsOfLabel;
            NoticePanel = $NoticePanel; NoticeLabel = $NoticeLabel;
            GridContainer = $GridContainer; Grid = $grid; StateLabel = $StateLabel; DetailLabel = $DetailLabel;
            HelpButton = $HelpButton; LogoutButton = $LogoutButton;
            BodyScroll = $bodyScroll; Body = $body; SummaryTable = $summaryTable; Filters = $filters
        };
        State = $state; GridBoldFont = $gridBoldFont; LayoutGuard = $false
    }
    $form.Tag = $ui
    $bodyScroll.Tag = $ui
    $grid.Tag = $ui
    foreach ($name in @('SearchBox', 'QueryButton', 'ClearButton', 'KindFilter', 'AccessFilter', 'SessionFilter', 'AutoRefreshCheck', 'RefreshButton', 'PrevButton', 'NextButton', 'HelpButton', 'LogoutButton')) { $ui.Controls[$name].Tag = $ui }

    $autoTimer = [System.Windows.Forms.Timer]::new()
    $autoTimer.Interval = 30000
    $autoTimer.Tag = $ui
    $autoTimer.Add_Tick({ param($sender, $eventArgs) Invoke-ConsoleDashboardAutoTick -Ui $sender.Tag })
    $state.AutoTimer = $autoTimer
    $sessionTimer = [System.Windows.Forms.Timer]::new()
    $sessionTimer.Interval = 1000
    $sessionTimer.Tag = $ui
    $sessionTimer.Add_Tick({ param($sender, $eventArgs) Invoke-ConsoleDashboardSessionTick -Ui $sender.Tag })
    $state.SessionTimer = $sessionTimer

    foreach ($mode in @('Create','Manage','Trash')) {
        $button = $ui.Controls[$mode + 'Button']
        $button.Name = $mode + 'Button'; $button.Tag = $ui
        $button.Add_Click({ param($sender,$e) Invoke-ConsoleControl $sender.Tag ($sender.Name.Replace('Button','').ToLowerInvariant()) })
    }
    $SearchBox.Add_KeyDown({
        param($sender, $eventArgs)
        if ($eventArgs.KeyCode -eq [System.Windows.Forms.Keys]::Enter) { $eventArgs.SuppressKeyPress = $true; Invoke-ConsoleDashboardSearch -Ui $sender.Tag }
    })
    $QueryButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleDashboardSearch -Ui $sender.Tag })
    $ClearButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleDashboardClear -Ui $sender.Tag })
    $KindFilter.Add_SelectedIndexChanged({ param($sender, $eventArgs) Invoke-ConsoleDashboardFilterChanged -Ui $sender.Tag })
    $AccessFilter.Add_SelectedIndexChanged({ param($sender, $eventArgs) Invoke-ConsoleDashboardFilterChanged -Ui $sender.Tag })
    $SessionFilter.Add_SelectedIndexChanged({ param($sender, $eventArgs) Invoke-ConsoleDashboardFilterChanged -Ui $sender.Tag })
    $AutoRefreshCheck.Add_CheckedChanged({ param($sender, $eventArgs) Invoke-ConsoleDashboardAutoRefreshChanged -Ui $sender.Tag })
    $RefreshButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleDashboardRefresh -Ui $sender.Tag })
    $PrevButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleDashboardPage -Ui $sender.Tag -Delta (-1) })
    $NextButton.Add_Click({ param($sender, $eventArgs) Invoke-ConsoleDashboardPage -Ui $sender.Tag -Delta 1 })
    $HelpButton.Add_Click({ param($sender, $eventArgs) Open-ConsoleHelpWindow -Ui $sender.Tag })
    $LogoutButton.Add_Click({
        param($sender, $eventArgs)
        $u = $sender.Tag
        if ($u.State.Exiting) { return }
        Start-ConsoleDashboardLogout -Ui $u -Reason 'LoggedOut' -Notice '已退出登录，账号数据与身份信息已清除。' -TimeoutMs 4000 -ForAppExit $false
    })
    $grid.Add_SelectionChanged({
        param($sender, $eventArgs)
        $u = $sender.Tag
        if ($null -ne $u -and -not $u.State.Populating) { Update-ConsoleDashboardSelection -Ui $u }
    })
    $grid.Add_CurrentCellChanged({
        param($sender, $eventArgs)
        $u = $sender.Tag
        if ($null -ne $u -and -not $u.State.Populating) { Update-ConsoleDashboardSelection -Ui $u }
    })
    $bodyScroll.Add_Resize({ param($sender, $eventArgs) Update-ConsoleDashboardLayout -Ui $sender.Tag })

    $form.Add_Shown({
        param($sender, $eventArgs)
        $u = $sender.Tag; $st = $u.State
        if ($st.Exiting) { return }
        $st.Initialized = $true
        Update-ConsoleDashboardLayout -Ui $u
        if ($null -ne $st.SessionTimer) { $st.SessionTimer.Start() }
        $query = Get-ConsoleDashboardQueryFromControls -Ui $u -Page 1
        if ($null -eq $query) { $query = @{ page = 1; page_size = [int]$script:ConsolePageSize; kind = 'all'; access = 'all'; session = 'all'; q = '' } }
        Start-ConsoleDashboardQuery -Ui $u -Query $query
    })
    $form.Add_FormClosing({
        param($sender, $eventArgs)
        $u = $sender.Tag; $st = $u.State
        if ($st.AllowClose) {
            Stop-ConsoleDashboardTimers -Ui $u
            if ($null -ne $st.ActiveOperation) { Stop-ConsoleOperation -Operation $st.ActiveOperation }
            if ($null -ne $st.HelpForm -and -not $st.HelpForm.IsDisposed) { try { $st.HelpForm.Close() } catch { } }
            $oldSession = $st.Session
            $st.Session = $null
            if ($null -ne $oldSession) { Clear-ConsoleSession -Session $oldSession }
            $st.Items = @(); $st.Summary = $null
            return
        }
        if ($st.Exiting) { $eventArgs.Cancel = $true; return }
        $eventArgs.Cancel = $true
        if ($null -eq $st.Session) {
            $st.EndReason = 'Closed'; $st.AllowClose = $true
            try { $sender.Close() } catch { }
            return
        }
        $st.EndReason = 'Closed'
        Start-ConsoleDashboardLogout -Ui $u -Reason 'Closed' -Notice '' -TimeoutMs 1500 -ForAppExit $true
    })
    $form.Add_FormClosed({
        param($sender, $eventArgs)
        $u = $sender.Tag; $st = $u.State
        Stop-ConsoleDashboardTimers -Ui $u
        if ($null -ne $st.AutoTimer) { try { $st.AutoTimer.Dispose() } catch { }; $st.AutoTimer = $null }
        if ($null -ne $st.SessionTimer) { try { $st.SessionTimer.Dispose() } catch { }; $st.SessionTimer = $null }
        if ($null -ne $st.ActiveOperation) { Stop-ConsoleOperation -Operation $st.ActiveOperation }
        if ($null -ne $st.Session) { Clear-ConsoleSession -Session $st.Session; $st.Session = $null }
        $st.Items = @(); $st.Summary = $null
        Clear-ConsoleControl $u
    })

    Clear-ConsoleDashboardDisplay -Ui $ui
    $StateLabel.Text = '正在准备账号数据…'
    $StateLabel.ForeColor = Get-ConsoleColor $pal.Muted
    try { $form.PerformLayout(); Update-ConsoleDashboardLayout -Ui $ui } catch { }
    return $ui
}

function Start-ConsoleApplication {
    [System.Windows.Forms.Application]::EnableVisualStyles()
    [System.Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false)
    $address = $script:ConsoleDefaultAddress
    $notice = ''
    while ($true) {
        $login = New-ConsoleLoginWindow -InitialAddress $address -Notice $notice
        [void]$login.Form.ShowDialog()
        $address = [string]$login.State.Address
        if (-not $login.State.Authenticated -or $null -eq $login.State.Session) {
            $login.State.Session = $null
            try { $login.Form.Dispose() } catch { }
            break
        }
        $session = $login.State.Session
        $login.State.Session = $null
        $login.State.Authenticated = $false
        try { $login.Form.Dispose() } catch { }
        $dash = $null
        try {
            $dash = New-ConsoleDashboardWindow -Session $session
            [void]$dash.Form.ShowDialog()
            $reason = $dash.State.EndReason
            $notice = [string]$dash.State.NextNotice
            if (-not [string]::IsNullOrEmpty([string]$dash.State.NextAddress)) { $address = [string]$dash.State.NextAddress }
            $dash.State.Session = $null; $dash.State.Items = @(); $dash.State.Summary = $null
            try { $dash.Form.Dispose() } catch { }
            Clear-ConsoleSession -Session $session
            $session = $null
            if ($reason -eq 'LoggedOut' -or $reason -eq 'Expired' -or $reason -eq 'Reverify') { continue }
            break
        } catch {
            Clear-ConsoleSession -Session $session
            $session = $null
            if ($null -ne $dash) { try { $dash.State.AllowClose = $true; $dash.Form.Dispose() } catch { } }
            break
        }
    }
}

function Start-ConsoleDashboardLogout {
    param(
        [Parameter(Mandatory)]$Ui,
        [string]$Reason = 'LoggedOut',
        [string]$Notice = '',
        [int]$TimeoutMs = 3000,
        [bool]$ForAppExit = $false
    )
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting -or $null -eq $s.Session) { return }
    $origin = [string]$s.Session.Origin
    $token = [string]$s.Session.Token
    $s.EndReason = $Reason
    $s.NextAddress = $origin
    $s.NextNotice = $Notice
    $s.Exiting = $true
    Stop-ConsoleDashboardTimers -Ui $Ui
    if ($null -ne $s.ActiveOperation) { Stop-ConsoleOperation -Operation $s.ActiveOperation }
    Clear-ConsoleDashboardDisplay -Ui $Ui
    $c.ServerLabel.Text = ('服务器：' + $origin)
    $c.UserLabel.Text = '正在安全退出…'
    $c.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Muted
    $c.StateLabel.Text = '正在安全退出并清理本地会话…'
    $c.StateLabel.Visible = $true
    $c.StateLabel.BringToFront()
    Set-ConsoleDashboardInteractivity -Ui $Ui -Enabled $false
    $auth = $s.ControlSession
    if ($auth -and $auth.ExpiresAt -gt [DateTimeOffset]::UtcNow -and $auth.Token -cne $token) {
        $controlToken = $auth.Token; Clear-ConsoleControl $Ui
        [void](Start-ConsoleExchange -Owner $Ui -Method POST -Origin $origin -PathAndQuery '/api/admin-control/v1/logout' -BearerToken $controlToken -Fingerprint $s.Session.Instance -Kind Control -TimeoutMs 1500 -MaxBytes 4096 -Context @{Timeout=$TimeoutMs; Exit=$ForAppExit} -OnComplete {
            param($op)
            # 即使注销响应缺少实例证明，也必须继续撤销目录会话。
            if ($op.Result.Ok -and -not (Test-ConsoleInstanceEcho $op.Result.EchoValues $op.Owner.State.Session.Instance)) { $op.Owner.State.NextNotice = '管理注销未获核验，请重新测试连接。' }
            Start-ConsoleDirectoryLogout $op.Owner $op.Context.Timeout $op.Context.Exit
        })
    } else { Clear-ConsoleControl $Ui; Start-ConsoleDirectoryLogout $Ui $TimeoutMs $ForAppExit }
}

function Start-ConsoleDirectoryLogout {
    param($Ui,$TimeoutMs,$ForAppExit)
    $origin = $Ui.State.Session.Origin; $token = $Ui.State.Session.Token
    [void](Start-ConsoleExchange -Owner $Ui -Method 'POST' -Origin $origin -PathAndQuery '/api/admin-directory/logout' -BearerToken $token -Kind 'Logout' -TimeoutMs $TimeoutMs -MaxBytes 4096 -Context @{ ForAppExit = $ForAppExit } -OnComplete { param($op) Complete-ConsoleDashboardLogout -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleDashboardLogout {
    param([Parameter(Mandatory)]$Ui, $Operation)
    $s = $Ui.State
    $oldSession = $s.Session
    $s.Session = $null
    if ($null -ne $oldSession) { Clear-ConsoleSession -Session $oldSession }
    $Ui.Controls.ServerLabel.Text = '服务器：—'
    $Ui.Controls.UserLabel.Text = '管理员：—'
    $Ui.Controls.InstanceLabel.Text = '数据实例未核验'
    $Ui.Controls.ModeLabel.Text = '查询模式'
    $s.Items = @(); $s.Summary = $null; $s.AsOf = $null; $s.AsOfRaw = $null; $s.Total = 0
    $s.Query = @{ page = 1; page_size = [int]$script:ConsolePageSize; kind = 'all'; access = 'all'; session = 'all'; q = '' }
    $s.Loading = $false
    $s.AllowClose = $true
    try { $Ui.Form.Close() } catch { }
}

if ($MyInvocation.InvocationName -ne '.') {
    Start-ConsoleApplication
}
