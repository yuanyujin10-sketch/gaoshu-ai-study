# 高数 AI · 在线账号管理（独立只读桌面工具）
# Windows PowerShell 5.1 / WinForms / 内置 .NET
# 本文件可被 dot-source 做窗体测试；直接运行时才进入消息循环。

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Web.Extensions
Add-Type -AssemblyName System.Net.Http

$script:ConsoleServiceName = 'gaoshu-ai-study'
$script:ConsoleApiVersion = 1
$script:ConsoleDefaultAddress = 'http://127.0.0.1:8002'
$script:ConsolePageSize = 50
$script:ConsoleMaxQueryLength = 64
$script:ConsoleKindValues = @('all', 'admin', 'test', 'trial', 'paid', 'forever', 'free')
$script:ConsoleKindLabels = @('全部', '管理员', '测试服', '试用', '付费', '永久', '未开通')
$script:ConsoleAccessValues = @('all', 'ready', 'pending', 'expired', 'inactive')
$script:ConsoleAccessLabels = @('全部', '可使用', '待完成', '已到期', '未开通')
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
    return [pscustomobject]@{ Ok = $true; Origin = $canonical; Message = '' }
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
    param([Parameter(Mandatory)][string]$Text)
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

function Test-ConsoleDirectoryInfo {
    param($Object)
    try {
        Assert-ConsoleExactKeys -Object $Object -Keys @('service', 'version')
        $service = $Object['service']
        $version = $Object['version']
        if ($service -isnot [string] -or $service -cne $script:ConsoleServiceName) { return $false }
        if ($version -is [bool] -or -not ($version -is [int] -or $version -is [long])) { return $false }
        return ([long]$version -eq [long]$script:ConsoleApiVersion)
    } catch {
        return $false
    }
}

function ConvertFrom-ConsoleLoginPayload {
    param($Object, [Parameter(Mandatory)][string]$ExpectedUsername)
    Assert-ConsoleExactKeys -Object $Object -Keys @('token', 'expires_at', 'username', 'version')
    $token = $Object['token']
    if ($token -isnot [string] -or $token -cnotmatch '^[\x21-\x7E]{8,4096}$') { throw 'invalid token' }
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
        'test' { return '测试服' }
        'trial' { return '试用' }
        'paid' { return '付费' }
        'forever' { return '永久' }
        default { return '未开通' }
    }
}

function Get-ConsoleAccessLabel {
    param([string]$Access)
    switch ($Access) {
        'ready' { return '可使用' }
        'pending' { return '待完成' }
        'expired' { return '已到期' }
        default { return '未开通' }
    }
}

function Get-ConsoleItemAccess {
    param($Item)
    if ($Item.kind -eq 'admin') { return 'ready' }
    return [string]$Item.access
}

function Get-ConsoleProgressText {
    param($Item)
    if ($Item.kind -eq 'admin') { return '免做' }
    $survey = if ($Item.survey_done) { '问卷已完成' } else { '问卷未完成' }
    $share = '转发 {0}/{1}' -f $Item.share_visits, $Item.share_required
    if (-not $Item.gate_required) { return ('门槛关闭｜{0}｜{1}' -f $survey, $share) }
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
        [string]$ExpiresAtRaw = ''
    )
    if ([string]::IsNullOrEmpty($ExpiresAtRaw)) { $ExpiresAtRaw = $ExpiresAt.ToString('o', [System.Globalization.CultureInfo]::InvariantCulture) }
    return @{ Origin = $Origin; Token = $Token; Username = $Username; ExpiresAt = $ExpiresAt; ExpiresAtRaw = $ExpiresAtRaw }
}

function Clear-ConsoleSession {
    param($Session)
    if ($Session -is [hashtable]) {
        foreach ($key in @('Token', 'Username', 'ExpiresAt', 'ExpiresAtRaw', 'Origin')) {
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
    if ($StatusCode -ge 300 -and $StatusCode -lt 400) { return '服务器返回了重定向，为保护凭据已停止访问。' }
    if ($StatusCode -eq 401) {
        if ($Kind -eq 'Login') { return '用户名或密码不正确，或账号未获授权。' }
        if ($Kind -eq 'Logout') { return '退出登录请求未被服务器接受。' }
        return '管理员身份已失效，请重新测试连接并登录。'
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
    if ($Kind -eq 'Info') { return '该地址不是可确认的高数 AI 学习服务，请检查地址后重试。' }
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
            'Login' { $msg = '登录请求超时，请稍后重试。' }
            'Users' { $msg = '查询超时，请稍后重试。' }
            'Logout' { $msg = '退出请求超时。' }
            default { $msg = '请求超时，请稍后重试。' }
        }
        return @{ Ok = $false; StatusCode = $null; ErrorCode = 'timeout'; Message = $msg; Text = $null }
    }
    if ($isTls) { return @{ Ok = $false; StatusCode = $null; ErrorCode = 'tls'; Message = '安全连接失败，请检查服务器证书和地址。'; Text = $null } }
    if ($isIo) { return @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '与服务器的连接中断，请稍后重试。'; Text = $null } }
    return @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '无法连接学习服务器，请检查地址和网络后重试。'; Text = $null }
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
    $op.BearerToken = $null; $op.Body = $null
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
    $op.Owner = $null; $op.OnComplete = $null; $op.BearerToken = $null; $op.Body = $null
    $op.Timer = $null; $op.Client = $null; $op.Cts = $null; $op.Request = $null; $op.Response = $null; $op.Stream = $null; $op.Memory = $null
    Clear-ConsoleOwnerActiveOperation -Owner $owner -Operation $op
}

function Invoke-ConsoleOperationTick {
    param([Parameter(Mandatory)]$Operation)
    $op = $Operation
    if ($null -eq $op -or $op.Completed -or $op.Cancelled) { return }
    $result = $null
    try {
        if ($op.Phase -eq 'Sending') {
            if (-not $op.SendTask.IsCompleted) { return }
            $response = $op.SendTask.GetAwaiter().GetResult()
            $op.Response = $response
            $status = [int]$response.StatusCode
            if ($status -ne 200) {
                $message = Get-ConsoleHttpStatusMessage -StatusCode $status -Kind $op.Kind
                $result = @{ Ok = $false; StatusCode = $status; ErrorCode = 'http'; Message = $message; Text = $null }
            } else {
                $contentLength = $response.Content.Headers.ContentLength
                if ($null -ne $contentLength -and [long]$contentLength -gt $op.MaxBytes) {
                    $result = @{ Ok = $false; StatusCode = 200; ErrorCode = 'too_large'; Message = '服务器返回内容过大，已停止读取。'; Text = $null }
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
                $result = @{ Ok = $true; StatusCode = 200; ErrorCode = $null; Message = $null; Bytes = $bytes; Text = $text }
            } else {
                $op.Memory.Write($op.Buffer, 0, $read)
                if ($op.Memory.Length -gt $op.MaxBytes) {
                    $result = @{ Ok = $false; StatusCode = 200; ErrorCode = 'too_large'; Message = '服务器返回内容过大，已停止读取。'; Text = $null }
                } else {
                    $op.ReadTask = $op.Stream.ReadAsync($op.Buffer, 0, $op.Buffer.Length, $op.Cts.Token)
                    return
                }
            }
        }
    } catch {
        if ($op.Cancelled -or $op.Completed) { return }
        $result = ConvertTo-ConsoleExchangeError -Exception $_.Exception -Operation $op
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
        [Parameter(Mandatory)][ValidateSet('Info', 'Login', 'Users', 'Logout')][string]$Kind,
        [int]$TimeoutMs = 10000,
        [int]$MaxBytes = 524288,
        $Context = $null,
        $OnComplete = $null
    )
    $addr = Test-ConsoleServerAddress -Address $Origin
    if (-not $addr.Ok -or $addr.Origin -cne $Origin) { throw 'invalid server origin' }
    if ($null -eq $PathAndQuery -or $PathAndQuery -notmatch '^/api/admin-directory/' -or $PathAndQuery -match '[\x00-\x20\x7F#]') { throw 'invalid endpoint' }
    $hasToken = -not [string]::IsNullOrEmpty($BearerToken)
    if ($Kind -eq 'Info') {
        if ($Method -ne 'GET' -or $PathAndQuery -ne '/api/admin-directory/info' -or $hasToken -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid info request' }
    } elseif ($Kind -eq 'Login') {
        if ($Method -ne 'POST' -or $PathAndQuery -ne '/api/admin-directory/login' -or $hasToken -or [string]::IsNullOrEmpty($Body)) { throw 'invalid login request' }
    } elseif ($Kind -eq 'Logout') {
        if ($Method -ne 'POST' -or $PathAndQuery -ne '/api/admin-directory/logout' -or -not $hasToken -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid logout request' }
    } elseif ($Kind -eq 'Users') {
        if ($Method -ne 'GET' -or $PathAndQuery -notmatch '^/api/admin-directory/users\?' -or -not $hasToken -or -not [string]::IsNullOrEmpty($Body)) { throw 'invalid users request' }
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
        [void]$request.Headers.Accept.ParseAdd('application/json')
        $request.Headers.CacheControl = [System.Net.Http.Headers.CacheControlHeaderValue]::Parse('no-store')
        [void]$request.Headers.UserAgent.ParseAdd('GaoshuAdminOnline/1.0')
        $request.Version = [Version]'1.1'
        $cts = [System.Threading.CancellationTokenSource]::new()
        $cts.CancelAfter($TimeoutMs)
        $op = @{
            Owner = $Owner; Kind = $Kind; Origin = $Origin; Method = $Method; PathAndQuery = $PathAndQuery; Body = $Body; BearerToken = $BearerToken;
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
        $result = @{ Ok = $false; StatusCode = $null; ErrorCode = 'network'; Message = '无法连接学习服务器，请检查地址和网络后重试。'; Text = $null }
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
    Set-ConsoleLoginStatus -Ui $Ui -Text '正在连接并核对服务身份，请稍候…' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    [void](Start-ConsoleExchange -Owner $Ui -Method 'GET' -Origin $check.Origin -PathAndQuery '/api/admin-directory/info' -Kind 'Info' -TimeoutMs 8000 -MaxBytes 8192 -Context $check.Origin -OnComplete { param($op) Complete-ConsoleLoginTestConnection -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleLoginTestConnection {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Authenticated) { return }
    $s.Busy = $false
    $ok = $false
    if ($Operation.Result.Ok) {
        try {
            $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text
            $ok = Test-ConsoleDirectoryInfo -Object $obj
        } catch { $ok = $false }
    }
    if ($ok) {
        $s.Verified = $true
        $s.Origin = [string]$Operation.Context
        $s.Address = $s.Origin
        $c.AddressBox.Text = $s.Origin
        Set-ConsoleLoginBadge -Ui $Ui -Text '已确认：高数 AI 学习服务 · 接口 v1' -Tone Success
        Set-ConsoleLoginStatus -Ui $Ui -Text '服务身份已核对。请手动输入专用管理员用户名和密码。' -Tone Success
        Update-ConsoleLoginUi -Ui $Ui
        try { $c.UsernameBox.Focus() } catch { }
    } else {
        $s.Verified = $false; $s.Origin = $null
        $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
        Set-ConsoleLoginBadge -Ui $Ui -Text '服务身份未确认' -Tone Error
        if ($Operation.Result.Ok) { $msg = '该地址不是可确认的高数 AI 学习服务，请检查地址后重试。' }
        else { $msg = [string]$Operation.Result.Message }
        Set-ConsoleLoginStatus -Ui $Ui -Text $msg -Tone Error
        Update-ConsoleLoginUi -Ui $Ui
    }
}

function Invoke-ConsoleLoginChangeAddress {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Busy) { return }
    $s.Verified = $false; $s.Origin = $null
    $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
    Set-ConsoleLoginBadge -Ui $Ui -Text '尚未验证服务器' -Tone Info
    Set-ConsoleLoginStatus -Ui $Ui -Text '请修改服务器地址，然后重新测试连接。' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    try { $c.AddressBox.Focus(); $c.AddressBox.SelectAll() } catch { }
}

function Invoke-ConsoleLoginSubmit {
    param([Parameter(Mandatory)]$Ui)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Busy) { return }
    if (-not $s.Verified -or [string]::IsNullOrEmpty($s.Origin)) {
        Set-ConsoleLoginStatus -Ui $Ui -Text '请先测试连接并确认服务器身份。' -Tone Error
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
    $s.Busy = $true
    Set-ConsoleLoginStatus -Ui $Ui -Text '正在核对专用管理员身份…' -Tone Info
    Update-ConsoleLoginUi -Ui $Ui
    [void](Start-ConsoleExchange -Owner $Ui -Method 'POST' -Origin $origin -PathAndQuery '/api/admin-directory/login' -Body $body -Kind 'Login' -TimeoutMs 10000 -MaxBytes 8192 -Context ([pscustomobject]@{ Origin = $origin; Username = $username }) -OnComplete { param($op) Complete-ConsoleLoginSubmit -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleLoginSubmit {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    $s.Busy = $false
    $context = $Operation.Context
    $success = $false; $session = $null
    if ($Operation.Result.Ok -and $null -ne $context) {
        try {
            $obj = ConvertFrom-ConsoleJsonText -Text $Operation.Result.Text
            $login = ConvertFrom-ConsoleLoginPayload -Object $obj -ExpectedUsername ([string]$context.Username)
            $session = New-ConsoleSession -Origin ([string]$context.Origin) -Token $login.Token -Username $login.Username -ExpiresAt $login.ExpiresAt -ExpiresAtRaw $login.ExpiresAtRaw
            $success = $true
        } catch { $success = $false }
    }
    if ($success) {
        $c.PasswordBox.Text = ''
        $s.Authenticated = $true
        $s.Session = $session
        $s.Notice = ''
        $Ui.Form.DialogResult = [System.Windows.Forms.DialogResult]::OK
        $Ui.Form.Close()
        return
    }
    $s.Verified = $false; $s.Origin = $null
    $c.UsernameBox.Text = ''; $c.PasswordBox.Text = ''
    if ($Operation.Result.Ok) { $msg = '登录响应异常，请重新测试连接后重试。' }
    else { $msg = [string]$Operation.Result.Message }
    Set-ConsoleLoginBadge -Ui $Ui -Text '需要重新测试连接' -Tone Error
    Set-ConsoleLoginStatus -Ui $Ui -Text $msg -Tone Error
    Update-ConsoleLoginUi -Ui $Ui
}

function New-ConsoleLoginWindow {
    param(
        [AllowNull()][AllowEmptyString()][string]$InitialAddress = '',
        [AllowNull()][AllowEmptyString()][string]$Notice = ''
    )
    $pal = $script:ConsolePalette
    if ([string]::IsNullOrWhiteSpace($InitialAddress)) { $InitialAddress = $script:ConsoleDefaultAddress }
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
    $form.ClientSize = [System.Drawing.Size]::new(540, 525)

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
    $subtitle = New-ConsoleLabel -Text '独立只读账号查询工具 · 学生与项目管理员统一视图' -Font (New-ConsoleFont -Size 9.5) -ForeColor $pal.HeaderText -BackColor $pal.Navy -AutoSize $true
    $subtitle.Location = [System.Drawing.Point]::new(32, 64)
    $header.Controls.Add($subtitle)
    $pill = New-ConsoleLabel -Text '独立只读' -Font (New-ConsoleFont -Size 8.5 -Bold $true) -ForeColor $pal.HeaderAccent -BackColor '#12405A' -AutoSize $false -TextAlign ([System.Drawing.ContentAlignment]::MiddleCenter)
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
    for ($i = 0; $i -lt 13; $i++) { [void]$body.RowStyles.Add([System.Windows.Forms.RowStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0)) }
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

    $lblLoginHint = New-ConsoleLabel -Text '请先测试连接，确认服务身份后再输入专用管理员用户名和密码。' -Font (New-ConsoleFont -Size 8.8) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 0, 0, 8))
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

    $StatusLabel = New-ConsoleLabel -Text '请填写或确认服务器地址，然后点击“测试连接”。' -Font (New-ConsoleFont -Size 9) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(0, 2, 0, 8))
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
    $privacy = New-ConsoleLabel -Text '只读查询 · 不保存账号、密码或令牌' -Font (New-ConsoleFont -Size 8.5) -ForeColor $pal.Muted -BackColor $pal.Bg -AutoSize $true -TextAlign ([System.Drawing.ContentAlignment]::MiddleRight) -Dock ([System.Windows.Forms.DockStyle]::Fill) -Margin ([System.Windows.Forms.Padding]::new(8, 0, 0, 0))
    $footer.Controls.Add($privacy, 1, 0)
    $body.Controls.Add($footer, 0, 12)

    $ui = @{
        Kind = 'Login'; Form = $form;
        Controls = @{
            AddressBox = $AddressBox; TestButton = $TestButton; ChangeAddressButton = $ChangeAddressButton; VerifyBadge = $VerifyBadge;
            UsernameBox = $UsernameBox; PasswordBox = $PasswordBox; LoginButton = $LoginButton; StatusLabel = $StatusLabel; HelpButton = $HelpButton
        };
        State = @{
            Address = $InitialAddress.Trim(); Origin = $null; Verified = $false; Busy = $false; Authenticated = $false;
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
            if ($u.State.Verified -and -not $u.State.Busy) { if ($u.Controls.UsernameBox.Enabled) { try { $u.Controls.UsernameBox.Focus() } catch { } } }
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
        if (-not $u.State.Verified -and -not $u.State.Busy) { try { $u.Controls.AddressBox.Focus() } catch { } }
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
    $form.ClientSize = [System.Drawing.Size]::new(610, 555)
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
        @{ Title = '连接与登录'; Body = '先填写学习服务器根地址并点击“测试连接”。工具先核对服务身份与接口版本，确认对方是高数 AI 学习服务后才允许输入专用管理员用户名和密码。除本机回环地址 127.0.0.1、localhost、::1 可使用 http:// 外，其他服务器必须使用 https://。登录成功后地址锁定，退出或重新进入后需要重新测试连接。' },
        @{ Title = '谁可以登录与查看'; Body = '只有服务器本机审核开通的专用管理员账号（最多 2 名）可以登录本工具。学生账号与项目管理员都会出现在同一份只读列表中；管理员行在门槛与进度处显示“免做”。列表不展示邮箱、密保、邀请码、问卷内容、IP、设备名、密码哈希、API Key 或密钥。' },
        @{ Title = '如何理解账号状态与网页会话'; Body = '“使用状态”表示账号权益与门槛状态：可使用、待完成、已到期或未开通。“有效网页会话”只表示该账号存在未失效、未撤销的网页登录会话，不代表此刻在线；工具管理员登录不会计入网页登录，也不会改变最近网页登录时间。最近网页登录显示“暂无记录”仅表示没有历史记录可显示，例如网页注册后自动登录的新账号可能已有会话但暂无该记录。' },
        @{ Title = '账号在哪里维护'; Body = '本工具只读，不提供建号、改密、重置或撤权，不会修改任何学生资料。普通网页不显示管理员入口。专用管理员账号的创建、密码重置与撤权只在部署服务器本机按运维流程完成，并保持最多 2 名。请勿通过聊天、文档或截图索取、传递真实密码或令牌。' },
        @{ Title = '隐私、刷新与失败处理'; Body = '工具不保存用户名、密码、令牌或账号列表，不写日志，不支持导出，也不会将凭据发送到未经核对的服务地址。退出、切换站点、身份失效或查询失败时会清空当前显示并尽量注销；查询失败时不会把旧数据当成最新结果。可手动“立即刷新”，或勾选“每 30 秒自动刷新”。' }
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
    $footHint = New-ConsoleLabel -Text '仅只读查看 · 不在远程维护账号' -Font (New-ConsoleFont -Size 8.5) -ForeColor $pal.Muted -BackColor $pal.Surface -AutoSize $true -Dock ([System.Windows.Forms.DockStyle]::Fill)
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
    $map = @{ total = 'Total'; admins = 'Admins'; ready = 'Ready'; pending = 'Pending'; expired = 'Expired'; inactive = 'Inactive'; valid_sessions = 'ValidSessions' }
    foreach ($key in $map.Keys) {
        $label = $labels[$map[$key]]
        if ($null -eq $Summary) { $label.Text = '—' }
        else { $label.Text = ([long]$Summary[$key]).ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture) }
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
        ('注册 ' + $created), ('最近网页登录 ' + $last), ('权益到期 ' + $expiry),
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
        access = (Get-ConsoleSelectedValue -Combo $c.AccessFilter -Values $script:ConsoleAccessValues);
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
    if ($s.Exiting -or $null -eq $s.Session) { return }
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
    [void](Start-ConsoleExchange -Owner $Ui -Method 'GET' -Origin $origin -PathAndQuery $path -BearerToken $token -Kind 'Users' -TimeoutMs 12000 -MaxBytes 524288 -Context $s.Query.Clone() -OnComplete { param($op) Complete-ConsoleDashboardQuery -Ui $op.Owner -Operation $op })
}

function Complete-ConsoleDashboardQuery {
    param([Parameter(Mandatory)]$Ui, [Parameter(Mandatory)]$Operation)
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting) { return }
    $s.Loading = $false
    if (-not $Operation.Result.Ok) {
        if ($Operation.Result.ErrorCode -eq 'http' -and $Operation.Result.StatusCode -eq 401) {
            Close-ConsoleDashboardUnauthorized -Ui $Ui
            return
        }
        $message = if ($Operation.Result.Message) { [string]$Operation.Result.Message } else { '查询失败，请稍后重试。' }
        Show-ConsoleDashboardFailure -Ui $Ui -Message $message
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
    Set-ConsoleSummaryLabels -Ui $Ui -Summary $s.Summary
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
        $c.StateLabel.Text = ('没有符合条件的账号。' + "`r`n" + '可调整查询关键词或筛选条件后重试。')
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
    if ($s.Exiting -or $s.Loading -or $null -ne $s.ActiveOperation -or $null -eq $s.Session) { return }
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
    if ([DateTimeOffset]::UtcNow -ge $s.Session.ExpiresAt) {
        Start-ConsoleDashboardLogout -Ui $Ui -Reason 'Expired' -Notice '登录已过期，请重新测试连接并登录。' -TimeoutMs 1500 -ForAppExit $false
    }
}

function Close-ConsoleDashboardUnauthorized {
    param([Parameter(Mandatory)]$Ui, [string]$Notice = '登录状态已失效，请重新测试连接并登录。')
    $s = $Ui.State; $c = $Ui.Controls
    if ($s.Exiting) { return }
    $origin = [string]$s.NextAddress
    $s.Exiting = $true
    Stop-ConsoleDashboardTimers -Ui $Ui
    if ($null -ne $s.ActiveOperation) { Stop-ConsoleOperation -Operation $s.ActiveOperation }
    Clear-ConsoleDashboardDisplay -Ui $Ui
    $c.StateLabel.Text = '管理员身份已失效，正在返回登录…'
    $c.StateLabel.ForeColor = Get-ConsoleColor $script:ConsolePalette.Error
    $c.StateLabel.Visible = $true
    $c.StateLabel.BringToFront()
    $oldSession = $s.Session
    $s.Session = $null
    if ($null -ne $oldSession) { Clear-ConsoleSession -Session $oldSession }
    $s.EndReason = 'Expired'
    $s.NextAddress = $origin
    $s.NextNotice = $Notice
    $s.AllowClose = $true
    try { $Ui.Form.Close() } catch { }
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
    $UserLabel = New-ConsoleLabel -Text ('管理员：' + (ConvertTo-ConsoleDisplayText -Text $sessionUser -MaxLength 32)) -Font (New-ConsoleFont -Size 9) -ForeColor $pal.HeaderAccent -BackColor $pal.Navy -AutoSize $true -Margin ([System.Windows.Forms.Padding]::Empty)
    $infoFlow.Controls.Add($ServerLabel)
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
    $footerLabel = New-ConsoleLabel -Text '有效网页会话仅表示未失效、未撤销的网页登录，不代表此刻在线 · 管理员资料仅只读查看 · 不保存凭据、不写日志、不导出' -Font (New-ConsoleFont -Size 8.6) -ForeColor $pal.Muted -BackColor '#E8F1F6' -Dock ([System.Windows.Forms.DockStyle]::Fill) -TextAlign ([System.Drawing.ContentAlignment]::MiddleLeft) -AutoEllipsis $true -Padding ([System.Windows.Forms.Padding]::new(22, 0, 22, 0))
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
        @{ Caption = '待完成门槛'; Keys = @('Pending'); Color = $pal.Amber; Size = 18.0 },
        @{ Caption = '到期 / 未开通'; Keys = @('Expired', 'Inactive'); Color = $pal.Error; Size = 16.5 },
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
    $AccessFilter = New-ConsoleComboBox -Items $script:ConsoleAccessLabels -Width 84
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

    # 匹配总数、翻页、服务端更新时刻
    $statusStrip = [System.Windows.Forms.TableLayoutPanel]::new()
    $statusStrip.Dock = [System.Windows.Forms.DockStyle]::Fill
    $statusStrip.AutoSize = $true
    $statusStrip.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
    $statusStrip.ColumnCount = 3; $statusStrip.RowCount = 1
    $statusStrip.BackColor = Get-ConsoleColor $pal.Bg
    $statusStrip.Margin = [System.Windows.Forms.Padding]::new(0, 0, 0, 6)
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::Percent, 100))
    [void]$statusStrip.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new([System.Windows.Forms.SizeType]::AutoSize, 0))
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
        @{ Name = 'colExpiry'; Header = '权益到期'; Width = 124; Align = 'MiddleLeft' },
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
        Query = @{ page = 1; page_size = [int]$script:ConsolePageSize; kind = 'all'; access = 'all'; session = 'all'; q = '' };
        Items = @(); Total = 0; Summary = $null; AsOf = $null; AsOfRaw = $null; TotalPages = 1;
        Loading = $false; Populating = $false; SyncingControls = $false; Exiting = $false; AllowClose = $false; Initialized = $false;
        ActiveOperation = $null; AutoTimer = $null; SessionTimer = $null;
        EndReason = $null; NextNotice = ''; NextAddress = $originCheck.Origin; HelpForm = $null
    }
    $ui = @{
        Kind = 'Dashboard'; Form = $form;
        Controls = @{
            ServerLabel = $ServerLabel; UserLabel = $UserLabel; SummaryValues = $summaryLabels;
            SearchBox = $SearchBox; QueryButton = $QueryButton; ClearButton = $ClearButton;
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
            if ($reason -eq 'LoggedOut' -or $reason -eq 'Expired') { continue }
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
    $s.Items = @(); $s.Summary = $null; $s.AsOf = $null; $s.AsOfRaw = $null; $s.Total = 0
    $s.Query = @{ page = 1; page_size = [int]$script:ConsolePageSize; kind = 'all'; access = 'all'; session = 'all'; q = '' }
    $s.Loading = $false
    $s.AllowClose = $true
    try { $Ui.Form.Close() } catch { }
}

if ($MyInvocation.InvocationName -ne '.') {
    Start-ConsoleApplication
}
