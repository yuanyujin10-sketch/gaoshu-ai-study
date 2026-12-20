# tests/control_roundtrip.ps1 — 真实 WinForms 增删改回环驱动（WinPS 5.1）。
# 凭据仅经 stdin 传入，不写入磁盘、不出现在结果里；全流程离屏（不 Show 任何窗口）。
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$script:Dashboard = $null
$script:Secrets = @()
$script:ConfirmResult = $true
$script:ConfirmPreviews = @()
$script:ModalJob = $null
$script:ResultPrefix = '@@LINK_RESULT@@'

function Send-Result($Data) {
    $json = $Data | ConvertTo-Json -Depth 10 -Compress
    [Console]::Out.WriteLine($script:ResultPrefix + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json)))
    [Console]::Out.Flush()
}
function Add-Secret([string]$Value) {
    if (-not [string]::IsNullOrEmpty($Value) -and ($script:Secrets -notcontains $Value)) { $script:Secrets += $Value }
}
function Clean([string]$Text) {
    if ($null -eq $Text) { return '' }
    foreach ($s in $script:Secrets) { if ($s) { $Text = $Text.Replace([string]$s, '***') } }
    $Text = [regex]::Replace($Text, '[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}', '***@***')
    return $Text
}
function Get-Field($Obj, [string]$Name) {
    if ($null -eq $Obj) { return $null }
    if ($Obj -is [System.Collections.IDictionary]) {
        if ($Obj.Contains($Name)) { return $Obj[$Name] }
        return $null
    }
    $prop = $Obj.PSObject.Properties[$Name]
    if ($null -ne $prop) { return $prop.Value }
    return $null
}
function TextOf($Control) { if ($null -eq $Control) { return $null }; try { return [string]$Control.Text } catch { return $null } }
function VisibleFlag($Control) {
    if ($null -eq $Control) { return $null }
    try { return [bool]([System.Windows.Forms.Control].GetMethod('GetState', [Reflection.BindingFlags]'NonPublic,Instance').Invoke($Control, @([int]2))) } catch { return $null }
}
function Wait-Idle($Ui, [string]$Mode) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt 30000) {
        [System.Windows.Forms.Application]::DoEvents()
        $st = $Ui.State
        if ($Mode -eq 'Login') { if ((-not $st.Busy) -and ($null -eq $st.ActiveOperation)) { return $true } }
        elseif ($Mode -eq 'Logout') { if (($null -eq $st.Session) -and [bool]$st.AllowClose) { return $true } }
        else { if ((-not $st.Loading) -and ($null -eq $st.ActiveOperation)) { return $true } }
        Start-Sleep -Milliseconds 15
    }
    return $false
}
function Wait-DashboardSettled($Ui, [int]$TimeoutMs = 30000) {
    $sw = [Diagnostics.Stopwatch]::StartNew(); $idleSince = $null
    while ($sw.ElapsedMilliseconds -lt $TimeoutMs) {
        [System.Windows.Forms.Application]::DoEvents()
        $st = $Ui.State
        $busy = (-not [bool](Get-Field $st 'Initialized')) -or [bool](Get-Field $st 'Loading') -or ($null -ne (Get-Field $st 'ActiveOperation'))
        if (-not $busy) {
            if ($null -eq $idleSince) { $idleSince = $sw.ElapsedMilliseconds }
            if (($sw.ElapsedMilliseconds - $idleSince) -ge 250) { return $true }
        } else { $idleSince = $null }
        Start-Sleep -Milliseconds 15
    }
    return $false
}
function Get-SafeItems($State) {
    $items = @()
    foreach ($it in @(Get-Field $State 'Items')) {
        if ($null -eq $it) { continue }
        $item = [ordered]@{
            id = [long](Get-Field $it 'id'); username = (Clean ([string](Get-Field $it 'username')))
            kind = (Clean ([string](Get-Field $it 'kind'))); access = (Clean ([string](Get-Field $it 'access')))
            has_session = [bool](Get-Field $it 'has_session')
        }
        foreach ($key in @('status', 'account_status', 'version', 'email_masked', 'is_admin')) {
            $value = Get-Field $it $key
            if ($null -ne $value) {
                if ($key -eq 'version') { $item[$key] = [long]$value }
                elseif ($key -eq 'is_admin') { $item[$key] = [bool]$value }
                else { $item[$key] = (Clean ([string]$value)) }
            }
        }
        $items += $item
    }
    return $items
}
function Snapshot($Ui, [string]$Step) {
    $s = $Ui.State; $c = $Ui.Controls
    $rows = @()
    if ($null -ne $c['Grid']) {
        foreach ($row in $c['Grid'].Rows) {
            $new = $false; try { $new = [bool]$row.IsNewRow } catch { }
            if ($new) { continue }
            $cells = @(); foreach ($cell in $row.Cells) { $v = ''; try { if ($null -ne $cell.Value) { $v = [string]$cell.Value } } catch { }; $cells += (Clean $v) }
            $rows += [ordered]@{ cells = $cells }
        }
    }
    return [ordered]@{
        step = $Step; total = [long](Get-Field $s 'Total'); items = @(Get-SafeItems $s); grid_rows = @($rows)
        exiting = [bool](Get-Field $s 'Exiting'); has_session = ($null -ne (Get-Field $s 'Session'))
        has_control_session = ($null -ne (Get-Field $s 'ControlSession'))
        notice = (Clean ([string](TextOf $c['NoticeLabel'])))
        notice_visible = (VisibleFlag $c['NoticeLabel']); notice_panel_visible = (VisibleFlag $c['NoticePanel'])
        state_label = (Clean ([string](TextOf $c['StateLabel'])))
        instance_label = (Clean ([string](TextOf $c['InstanceLabel'])))
        detail_label = (Clean ([string](TextOf $c['DetailLabel'])))
    }
}
function CtFindForm([string]$Name) {
    foreach ($form in @([System.Windows.Forms.Application]::OpenForms)) {
        if ($null -eq $form -or $form.IsDisposed) { continue }
        try { if ([string]$form.Name -eq $Name) { return $form } } catch { }
    }
    return $null
}
function CtFindControl($Parent, [string]$Name) {
    if ($null -eq $Parent) { return $null }
    $found = $Parent.Controls.Find($Name, $true)
    if ($null -ne $found -and $found.Count -gt 0) { return $found[0] }
    return $null
}
function CtParkForm($Form) {
    if ($null -eq $Form) { return }
    try {
        $Form.ShowInTaskbar = $false
        $Form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
        $Form.Location = [System.Drawing.Point]::new(-32000, -32000)
        $Form.Opacity = 0
    } catch { }
}
function CtCloseModals {
    foreach ($name in @('ControlLogin', 'ControlEdit', 'ControlTrash')) {
        $form = CtFindForm $name
        if ($null -ne $form) { try { $form.Close() } catch { } }
    }
}
function CtSelectDashboardRow($Ui, [string]$TargetId, [string]$TargetName) {
    $grid = $Ui.Controls['Grid']
    if ($null -eq $grid) { return $false }
    for ($i = 0; $i -lt $grid.Rows.Count; $i++) {
        $row = $grid.Rows[$i]
        $new = $false; try { $new = [bool]$row.IsNewRow } catch { }
        if ($new) { continue }
        $cells = @(); foreach ($cell in $row.Cells) { $v = ''; try { if ($null -ne $cell.Value) { $v = ([string]$cell.Value).Trim() } } catch { }; $cells += $v }
        $match = $false
        if ($TargetName -and ($cells -contains $TargetName)) { $match = $true }
        if (-not $match -and $TargetId -and ($cells -contains $TargetId)) { $match = $true }
        if ($match) {
            $grid.ClearSelection(); $grid.CurrentCell = $row.Cells[0]; $row.Selected = $true
            return $true
        }
    }
    return $false
}
function CtRowMatches($Row, [string]$TargetId, [string]$TargetName) {
    $cells = @(); foreach ($cell in $Row.Cells) { $v = ''; try { if ($null -ne $cell.Value) { $v = ([string]$cell.Value).Trim() } } catch { }; $cells += $v }
    if ($TargetName -and ($cells -contains $TargetName)) { return $true }
    if ($TargetId -and ($cells -contains $TargetId)) { return $true }
    if ($TargetName) { foreach ($c in $cells) { if ($c.Contains($TargetName)) { return $true } } }
    return $false
}
function CtSetEditFields($Form, $Job) {
    $actionBox = CtFindControl $Form 'ActionBox'
    if ($Job.Mode -ne 'create' -and $null -ne $actionBox) {
        if ($Job.ActionIndex -lt 0 -or $Job.ActionIndex -ge $actionBox.Items.Count) { throw 'action index out of range' }
        $actionBox.SelectedIndex = $Job.ActionIndex
    }
    $usernameBox = CtFindControl $Form 'UsernameBox'
    if ($null -ne $usernameBox -and $null -ne $Job.Username) { $usernameBox.Text = [string]$Job.Username }
    $emailModeBox = CtFindControl $Form 'EmailMode'
    if ($Job.Mode -ne 'create' -and $null -ne $emailModeBox -and $Job.EmailMode -ge 0) {
        if ($Job.EmailMode -ge $emailModeBox.Items.Count) { throw 'email mode index out of range' }
        $emailModeBox.SelectedIndex = $Job.EmailMode
    }
    $emailBox = CtFindControl $Form 'EmailBox'
    if ($null -ne $emailBox -and $null -ne $Job.Email -and ($Job.Mode -eq 'create' -or $Job.EmailMode -eq 1)) {
        $emailBox.Text = [string]$Job.Email
    }
    $reasonBox = CtFindControl $Form 'ReasonBox'
    if ($null -ne $reasonBox) { $reasonBox.Text = [string]$Job.Reason }
    if ($null -ne $Job.Password) {
        $passwordBox = CtFindControl $Form 'PasswordBox'
        if ($null -ne $passwordBox) { $passwordBox.Text = [string]$Job.Password }
        $repeatBox = CtFindControl $Form 'RepeatBox'
        if ($null -ne $repeatBox) { $repeatBox.Text = [string]$Job.Password }
    }
}
function CtModalTick {
    $job = $script:ModalJob
    if ($null -eq $job) { return }
    try {
        if ($job.Stopwatch.ElapsedMilliseconds -gt [int]$job.TimeoutMs) {
            $job.Error = 'control modal timeout'
            try { $job.Timer.Stop() } catch { }
            CtCloseModals
            return
        }
        $login = CtFindForm 'ControlLogin'
        if ($null -ne $login) {
            CtParkForm $login
            $job.SawLogin = $true
            if (-not $job.LoginSubmitted) {
                $box = CtFindControl $login 'PasswordBox'
                $btn = CtFindControl $login 'SubmitButton'
                if ($null -eq $box -or $null -eq $btn) { throw 'ControlLogin controls missing' }
                $box.Text = [string]$job.ControlPassword
                $btn.PerformClick()
                $job.LoginSubmitted = $true
            }
            return
        }
        $edit = CtFindForm 'ControlEdit'
        if ($null -ne $edit) {
            CtParkForm $edit
            $job.SawEdit = $true
            if (-not $job.EditSubmitted) {
                CtSetEditFields $edit $job
                $btn = CtFindControl $edit 'SubmitButton'
                if ($null -eq $btn) { throw 'ControlEdit SubmitButton missing' }
                $btn.PerformClick()
                $job.EditSubmitted = $true
            }
            return
        }
        $trash = CtFindForm 'ControlTrash'
        if ($null -ne $trash) {
            CtParkForm $trash
            $job.SawTrash = $true
            if (-not $job.TrashSubmitted) {
                $grid = CtFindControl $trash 'TrashGrid'
                if ($null -eq $grid) { throw 'ControlTrash TrashGrid missing' }
                $targetRow = $null
                foreach ($row in $grid.Rows) {
                    $new = $false; try { $new = [bool]$row.IsNewRow } catch { }
                    if ($new) { continue }
                    if (CtRowMatches $row ([string]$job.TargetId) ([string]$job.TargetUsername)) { $targetRow = $row; break }
                }
                if ($null -ne $targetRow) {
                    $reasonBox = CtFindControl $trash 'ReasonBox'
                    if ($null -ne $reasonBox) { $reasonBox.Text = [string]$job.Reason }
                    $grid.ClearSelection(); $grid.CurrentCell = $targetRow.Cells[0]; $targetRow.Selected = $true
                    $btn = CtFindControl $trash 'SubmitButton'
                    if ($null -eq $btn) { throw 'ControlTrash SubmitButton missing' }
                    $btn.PerformClick()
                    $job.TrashSubmitted = $true
                }
            }
            return
        }
    } catch {
        $job.Error = (Clean ([string]$_.Exception.Message))
        try { $job.Timer.Stop() } catch { }
        CtCloseModals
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
                $script:ConfirmResult = $true
                $script:ConfirmPreviews = @()
                function Confirm-ConsoleAction { param($Owner, $Preview) $script:ConfirmPreviews += [string]$Preview; return [bool]$script:ConfirmResult }
                $response = [ordered]@{ ok = $true; cmd = 'init' }
            }
            'connect' {
                $address = [string]$req.address
                $pass = [string]$req.password; Add-Secret $pass
                $login = New-ConsoleLoginWindow -InitialAddress $address
                Invoke-ConsoleLoginTestConnection -Ui $login
                [void](Wait-Idle $login 'Login')
                $verified = [bool]$login.State.Verified
                $pinEmpty = (@(Get-ChildItem -LiteralPath $script:ConsolePinDirectory -Force -ErrorAction SilentlyContinue).Count -eq 0)
                $result = [ordered]@{ ok = $true; cmd = 'connect'; verified = $verified; pin_empty_before_login = $pinEmpty; logged_in = $false; dashboard = $null }
                if ($verified) {
                    $login.Controls.UsernameBox.Text = [string]$req.username
                    $login.Controls.PasswordBox.Text = $pass
                    Invoke-ConsoleLoginSubmit -Ui $login
                    [void](Wait-Idle $login 'Login')
                    if ($login.State.Authenticated -and $null -ne $login.State.Session) {
                        $session = $login.State.Session
                        try { if ($null -ne $session['Token']) { Add-Secret ([string]$session['Token']) } } catch { }
                        $result.logged_in = $true
                        $dash = New-ConsoleDashboardWindow -Session $session
                        $script:Dashboard = $dash
                        try { $login.Form.Dispose() } catch { }
                        # 仅离屏不可见显示（Opacity=0）：让主窗按钮可点击、模态框以离屏主窗为父；不激活任何真实窗口。
                        $form = $dash.Form
                        $form.WindowState = [System.Windows.Forms.FormWindowState]::Normal
                        $form.Size = [System.Drawing.Size]::new(1320, 820)
                        $form.ShowInTaskbar = $false
                        $form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
                        $form.Location = [System.Drawing.Point]::new(-32000, -32000)
                        $form.Opacity = 0
                        $form.Show()
                        [System.Windows.Forms.Application]::DoEvents()
                        [void](Wait-DashboardSettled $dash 30000)
                        $result.dashboard = Snapshot $dash 'initial'
                    } else { try { $login.Form.Dispose() } catch { } }
                } else { try { $login.Form.Dispose() } catch { } }
                $response = $result
            }
            'refresh' {
                if ($null -eq $script:Dashboard) { throw 'dashboard not ready' }
                $dash = $script:Dashboard
                Invoke-ConsoleDashboardRefresh -Ui $dash
                $settled = Wait-DashboardSettled $dash 30000
                $response = [ordered]@{ ok = $true; cmd = 'refresh'; settled = $settled; dashboard = (Snapshot $dash ([string]$req.step)) }
            }
            'confirm' {
                $script:ConfirmResult = [bool]$req.allow
                $response = [ordered]@{ ok = $true; cmd = 'confirm'; allow = $script:ConfirmResult }
            }
            'action' {
                if ($null -eq $script:Dashboard) { throw 'dashboard not ready' }
                $dash = $script:Dashboard
                if (-not (Wait-DashboardSettled $dash 30000)) { throw 'dashboard busy before action' }
                $mode = [string]$req.mode
                if ($mode -notin @('create', 'manage', 'trash')) { throw ('unknown action mode: ' + $mode) }
                $password = Get-Field $req 'password'; if ($null -ne $password) { Add-Secret ([string]$password) }
                $controlPassword = Get-Field $req 'control_password'; if ($null -ne $controlPassword) { Add-Secret ([string]$controlPassword) }
                $email = Get-Field $req 'email'; if ($null -ne $email) { Add-Secret ([string]$email) }
                if ($mode -eq 'manage') {
                    $selected = CtSelectDashboardRow $dash ([string](Get-Field $req 'target_id')) ([string](Get-Field $req 'target_username'))
                    if (-not $selected) { throw 'target row not found' }
                    [System.Windows.Forms.Application]::DoEvents()
                }
                $buttonName = 'CreateButton'
                if ($mode -eq 'manage') { $buttonName = 'ManageButton' }
                elseif ($mode -eq 'trash') { $buttonName = 'TrashButton' }
                $button = $dash.Controls[$buttonName]
                if ($null -eq $button) { throw ('button missing: ' + $buttonName) }
                $actionIndex = -1; $v = Get-Field $req 'action_index'; if ($null -ne $v) { $actionIndex = [int]$v }
                $emailMode = -1; $v = Get-Field $req 'email_mode'; if ($null -ne $v) { $emailMode = [int]$v }
                $job = @{
                    Dashboard = $dash; Mode = $mode; ActionIndex = $actionIndex; EmailMode = $emailMode
                    Username = (Get-Field $req 'username'); Email = $email; Password = $password; ControlPassword = $controlPassword; Reason = (Get-Field $req 'reason')
                    TargetId = (Get-Field $req 'target_id'); TargetUsername = (Get-Field $req 'target_username')
                    LoginSubmitted = $false; EditSubmitted = $false; TrashSubmitted = $false
                    SawLogin = $false; SawEdit = $false; SawTrash = $false; Error = $null; Timer = $null
                    Stopwatch = [Diagnostics.Stopwatch]::StartNew(); TimeoutMs = 30000
                }
                $previewStart = $script:ConfirmPreviews.Count
                $timer = New-Object System.Windows.Forms.Timer
                $timer.Interval = 75
                $timer.Add_Tick({ CtModalTick })
                $job.Timer = $timer
                $script:ModalJob = $job
                $timer.Start()
                try { $button.PerformClick() } finally {
                    try { $timer.Stop() } catch { }
                    try { $timer.Dispose() } catch { }
                }
                $job.Timer = $null
                $script:ModalJob = $null
                if ($null -ne $job.Error) { throw [string]$job.Error }
                $settled = Wait-DashboardSettled $dash 30000
                if (-not $settled) { throw 'dashboard did not settle after action' }
                $previews = @()
                for ($i = $previewStart; $i -lt $script:ConfirmPreviews.Count; $i++) { $previews += (Clean ([string]$script:ConfirmPreviews[$i])) }
                $response = [ordered]@{
                    ok = $true; cmd = 'action'; settled = $settled; mode = $mode
                    saw_login = [bool]$job.SawLogin; saw_edit = [bool]$job.SawEdit; saw_trash = [bool]$job.SawTrash
                    confirm_previews = @($previews); dashboard = (Snapshot $dash ([string](Get-Field $req 'step')))
                }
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
