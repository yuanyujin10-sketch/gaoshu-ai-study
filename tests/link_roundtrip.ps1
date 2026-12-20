# tests/link_roundtrip.ps1 — 最小 WinPS 5.1 驱动：dot-source 真实管理工具，stdin JSON 命令 -> stdout 结果。
# 凭据只经 stdin 传入，不写磁盘、不进命令行、不出现在结果中；不 Show 任何窗口。
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$script:Dashboard = $null
$script:Secrets = @()

function Send-Result($Data) {
    $json = $Data | ConvertTo-Json -Depth 8 -Compress
    [Console]::Out.WriteLine('@@LINK_RESULT@@' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json)))
    [Console]::Out.Flush()
}
function Clean([string]$Text) {
    foreach ($s in $script:Secrets) { if ($s) { $Text = $Text.Replace([string]$s, '***') } }
    return $Text
}
function Wait-Idle($Ui, [string]$Mode) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt 30000) {
        [System.Windows.Forms.Application]::DoEvents()
        $st = $Ui.State
        if ($Mode -eq 'Login') { if ((-not $st.Busy) -and ($null -eq $st.ActiveOperation)) { return $true } }
        elseif ($Mode -eq 'Dashboard') { if ((-not $st.Loading) -and ($null -eq $st.ActiveOperation)) { return $true } }
        else { if (($null -eq $st.Session) -and [bool]$st.AllowClose) { return $true } }
        Start-Sleep -Milliseconds 15
    }
    return $false
}
function TextOf($Control) { if ($null -eq $Control) { return $null }; try { return [string]$Control.Text } catch { return $null } }
function VisibleFlag($Control) {
    if ($null -eq $Control) { return $null }
    try { return [bool]([System.Windows.Forms.Control].GetMethod('GetState', [Reflection.BindingFlags]'NonPublic,Instance').Invoke($Control, @([int]2))) } catch { return $null }
}
function Snapshot($Ui, [string]$Step) {
    $s = $Ui.State; $c = $Ui.Controls
    $summary = $null
    if ($null -ne $s.Summary) {
        $summary = [ordered]@{}
        foreach ($k in @('total','admins','ready','pending','expired','inactive','valid_sessions')) { $summary[$k] = [long]$s.Summary[$k] }
    }
    $items = @()
    foreach ($it in @($s.Items)) {
        if ($null -eq $it) { continue }
        $items += [ordered]@{
            id = [long]$it.id; username = [string]$it.username; kind = [string]$it.kind; access = [string]$it.access
            gate_required = [bool]$it.gate_required; survey_done = [bool]$it.survey_done
            share_visits = [long]$it.share_visits; share_required = [long]$it.share_required; has_session = [bool]$it.has_session
        }
    }
    $rows = @()
    if ($null -ne $c['Grid']) {
        foreach ($row in $c['Grid'].Rows) {
            $new = $false; try { $new = [bool]$row.IsNewRow } catch { }
            if ($new) { continue }
            $cells = @(); foreach ($cell in $row.Cells) { $v = ''; try { if ($null -ne $cell.Value) { $v = [string]$cell.Value } } catch { }; $cells += $v }
            $rows += [ordered]@{ cells = $cells }
        }
    }
    return [ordered]@{
        step = $Step; summary = $summary; total = [long]$s.Total; items = @($items); grid_rows = @($rows)
        exiting = [bool]$s.Exiting; has_session = ($null -ne $s.Session)
        student_hint = (TextOf $c['StudentHintLabel']); student_hint_visible = (VisibleFlag $c['StudentHintLabel'])
        instance_label = (TextOf $c['InstanceLabel']); state_label = (TextOf $c['StateLabel'])
    }
}

$running = $true
while ($running) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) { break }
    if ([string]::IsNullOrWhiteSpace($line)) { continue }
    $cmd = ''; $response = $null
    try {
        $req = $line | ConvertFrom-Json
        $cmd = [string]$req.cmd
        switch ($cmd) {
            'init' {
                . ([string]$req.script)
                $pinDir = [string]$req.pin_dir
                if ([string]::IsNullOrWhiteSpace($pinDir) -or -not [IO.Path]::IsPathRooted($pinDir)) { throw 'pin_dir must be an absolute test path' }
                $fullPinDir = [IO.Path]::GetFullPath($pinDir)
                $realPinDir = [IO.Path]::GetFullPath((Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'GaoshuAI\AdminConsole\instances'))
                $realPrefix = $realPinDir.TrimEnd('\') + '\'
                if ($fullPinDir.TrimEnd('\') -ieq $realPinDir.TrimEnd('\') -or $fullPinDir.StartsWith($realPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'refuse to use the real local pin directory' }
                if (-not (Test-Path -LiteralPath $fullPinDir -PathType Container)) { [void][IO.Directory]::CreateDirectory($fullPinDir) }
                $script:ConsolePinDirectory = $fullPinDir
                $response = [ordered]@{ ok = $true; cmd = 'init' }
            }
            'connect' {
                $address = [string]$req.address
                $pass = [string]$req.password; $script:Secrets += $pass
                $login = New-ConsoleLoginWindow -InitialAddress $address
                $hasInstanceBox = $login.Controls.ContainsKey('InstanceBox')
                Invoke-ConsoleLoginTestConnection -Ui $login
                [void](Wait-Idle $login 'Login')
                $verified = [bool]$login.State.Verified
                $pinEmpty = (@(Get-ChildItem -LiteralPath $script:ConsolePinDirectory -Force -ErrorAction SilentlyContinue).Count -eq 0)
                $result = [ordered]@{ ok = $true; cmd = 'connect'; verified = $verified; has_instance_box = $hasInstanceBox; pin_empty_before_login = $pinEmpty; logged_in = $false; dashboard = $null }
                if ($verified) {
                    $login.Controls.UsernameBox.Text = [string]$req.username
                    $login.Controls.PasswordBox.Text = $pass
                    Invoke-ConsoleLoginSubmit -Ui $login
                    [void](Wait-Idle $login 'Login')
                    if ($login.State.Authenticated -and $null -ne $login.State.Session) {
                        $session = $login.State.Session
                        try { if ($session.ContainsKey('Token')) { $script:Secrets += [string]$session['Token'] } } catch { }
                        $result.logged_in = $true
                        $dash = New-ConsoleDashboardWindow -Session $session
                        $script:Dashboard = $dash
                        try { $login.Form.Dispose() } catch { }
                        Invoke-ConsoleDashboardRefresh -Ui $dash
                        [void](Wait-Idle $dash 'Dashboard')
                        $result.dashboard = Snapshot $dash 'initial'
                    } else { try { $login.Form.Dispose() } catch { } }
                } else { try { $login.Form.Dispose() } catch { } }
                $response = $result
            }
            'refresh' {
                if ($null -eq $script:Dashboard) { throw 'dashboard not ready' }
                $dash = $script:Dashboard
                Invoke-ConsoleDashboardRefresh -Ui $dash
                $settled = Wait-Idle $dash 'Dashboard'
                $response = [ordered]@{ ok = $true; cmd = 'refresh'; settled = $settled; dashboard = (Snapshot $dash ([string]$req.step)) }
            }
            'logout' {
                if ($null -eq $script:Dashboard) { throw 'dashboard not ready' }
                $dash = $script:Dashboard
                Start-ConsoleDashboardLogout -Ui $dash -Reason 'LoggedOut' -Notice '' -TimeoutMs 5000 -ForAppExit $false
                $settled = Wait-Idle $dash 'Logout'
                $response = [ordered]@{
                    ok = $true; cmd = 'logout'; settled = $settled
                    session_cleared = ($null -eq $dash.State.Session); allow_close = [bool]$dash.State.AllowClose
                }
            }
            'quit' { Send-Result ([ordered]@{ ok = $true; cmd = 'quit' }); $response = $null; $running = $false }
            default { throw ('unknown cmd: ' + $cmd) }
        }
    } catch {
        $msg = ''; $lineNo = $null
        try { $msg = [string]$_.Exception.Message } catch { }
        try { $lineNo = $_.InvocationInfo.ScriptLineNumber } catch { }
        $response = [ordered]@{ ok = $false; cmd = $cmd; error = (Clean $msg); line = $lineNo }
    }
    if ($null -ne $response) { Send-Result $response }
}
