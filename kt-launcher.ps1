# ============================================================
#  KTRANSFORMERS ON AMD - the launcher window.
#  PowerShell 5.1 + WinForms. Zero install.
#
#  Starts the sglang-kt server (built by build-kt-app.cmd)
#  with the exact configuration the proof knock passed with,
#  waits until it answers, and gives it a plain ask box:
#  type, press Send, read the reply. The server runs hidden;
#  this window is its only face. Closing this window stops
#  the server - there is no hidden orphan.
#
#  The install root is read from kt-app-root.txt beside this
#  script when present (the build writes it), else the proven
#  default D:\ktransformers-amd-interface.
# ============================================================

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# Hide our own console window - the launcher also starts us
# -WindowStyle Hidden, this is the belt to that braces.
try {
    Add-Type -Namespace Win32 -Name ConsoleWindow -MemberDefinition '[DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow(); [DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr hWnd, int nCmdShow);'
    $hConsole = [Win32.ConsoleWindow]::GetConsoleWindow()
    if ($hConsole -ne [System.IntPtr]::Zero) { [void][Win32.ConsoleWindow]::ShowWindow($hConsole, 0) }
} catch { }

$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$Root = 'D:\ktransformers-amd-interface'
try {
    $RootFile = Join-Path $AppDir 'kt-app-root.txt'
    if (Test-Path $RootFile) {
        $FirstLine = (Get-Content -LiteralPath $RootFile -TotalCount 1)
        if ($FirstLine -and $FirstLine.Trim()) { $Root = $FirstLine.Trim() }
    }
} catch { }

$VPy       = Join-Path $Root '.venv\Scripts\python.exe'
$HfDir     = Join-Path $Root 'models\Qwen3-30B-A3B-Instruct-2507'
$GgufDir   = Join-Path $Root 'models\qwen3-30b-gguf'
$LogOut    = Join-Path $Root 'kt-launcher-server.log'
$LogErr    = Join-Path $Root 'kt-launcher-server.err.log'
$ModelName = 'Qwen3-30B-A3B-Instruct-2507'
$BaseUrl   = 'http://127.0.0.1:30000'

# ---------------- colours (house rule: dark only, no white backgrounds) ----------------
$CBack  = [System.Drawing.Color]::FromArgb(11, 14, 19)
$CPanel = [System.Drawing.Color]::FromArgb(17, 25, 39)
$CInk   = [System.Drawing.Color]::FromArgb(223, 231, 239)
$CDim   = [System.Drawing.Color]::FromArgb(159, 176, 195)
$CGold  = [System.Drawing.Color]::FromArgb(232, 179, 75)
$CTeal  = [System.Drawing.Color]::FromArgb(47, 212, 196)
$CLine  = [System.Drawing.Color]::FromArgb(34, 49, 74)
$CRed   = [System.Drawing.Color]::FromArgb(255, 107, 107)

$FontBody  = New-Object System.Drawing.Font('Segoe UI', 11)
$FontTitle = New-Object System.Drawing.Font('Segoe UI', 20, [System.Drawing.FontStyle]::Bold)
$FontHead  = New-Object System.Drawing.Font('Segoe UI', 12, [System.Drawing.FontStyle]::Bold)
$FontSmall = New-Object System.Drawing.Font('Segoe UI', 9)

# ---------------- state ----------------
$script:State      = 'stopped'   # stopped | starting | ready
$script:ServerProc = $null
$script:SendJob    = $null

# ---------------- the window ----------------
$Form = New-Object System.Windows.Forms.Form
$Form.Text = 'KTransformers on AMD'
$Form.ClientSize = New-Object System.Drawing.Size(760, 640)
$Form.MinimumSize = New-Object System.Drawing.Size(640, 520)
$Form.StartPosition = 'CenterScreen'
$Form.BackColor = $CBack
$Form.ForeColor = $CInk
$Form.Font = $FontBody

try {
    $IcoPath = Join-Path $AppDir 'kt-app.ico'
    if (Test-Path $IcoPath) { $Form.Icon = New-Object System.Drawing.Icon($IcoPath) }
} catch { }

$LblTitle = New-Object System.Windows.Forms.Label
$LblTitle.Text = 'KTransformers on AMD'
$LblTitle.Font = $FontTitle
$LblTitle.ForeColor = $CGold
$LblTitle.Location = New-Object System.Drawing.Point(20, 10)
$LblTitle.AutoSize = $true
$Form.Controls.Add($LblTitle)

$LblSub = New-Object System.Windows.Forms.Label
$LblSub.Text = 'Qwen3-30B-A3B-Instruct-2507, served by KTransformers (sglang-kt) on this machine. The experts run on the CPU; the AMD card carries the attention, the embedding and the output head.'
$LblSub.ForeColor = $CDim
$LblSub.Location = New-Object System.Drawing.Point(22, 56)
$LblSub.Size = New-Object System.Drawing.Size(716, 34)
$LblSub.Anchor = 'Top, Left, Right'
$Form.Controls.Add($LblSub)

$LblRoot = New-Object System.Windows.Forms.Label
$LblRoot.Text = 'Server seat: ' + $Root
$LblRoot.Font = $FontSmall
$LblRoot.ForeColor = $CDim
$LblRoot.Location = New-Object System.Drawing.Point(22, 94)
$LblRoot.AutoSize = $true
$Form.Controls.Add($LblRoot)

$LblStatus = New-Object System.Windows.Forms.Label
$LblStatus.Text = 'Status: stopped'
$LblStatus.Font = $FontHead
$LblStatus.ForeColor = $CDim
$LblStatus.Location = New-Object System.Drawing.Point(22, 118)
$LblStatus.AutoSize = $true
$Form.Controls.Add($LblStatus)

function New-HouseButton($Text, $X, $Y) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $Text
    $b.Location = New-Object System.Drawing.Point($X, $Y)
    $b.Size = New-Object System.Drawing.Size(150, 36)
    $b.BackColor = $CPanel
    $b.ForeColor = $CInk
    $b.FlatStyle = 'Flat'
    $b.FlatAppearance.BorderColor = $CLine
    $b.Font = $FontBody
    return $b
}

$BtnStart = New-HouseButton 'Start Server' 22 152
$BtnStop  = New-HouseButton 'Stop Server' 186 152
$Form.Controls.Add($BtnStart)
$Form.Controls.Add($BtnStop)

$LblAsk = New-Object System.Windows.Forms.Label
$LblAsk.Text = 'Ask'
$LblAsk.ForeColor = $CDim
$LblAsk.Location = New-Object System.Drawing.Point(22, 204)
$LblAsk.AutoSize = $true
$Form.Controls.Add($LblAsk)

$TxtPrompt = New-Object System.Windows.Forms.TextBox
$TxtPrompt.Location = New-Object System.Drawing.Point(22, 228)
$TxtPrompt.Size = New-Object System.Drawing.Size(716, 56)
$TxtPrompt.Anchor = 'Top, Left, Right'
$TxtPrompt.Multiline = $true
$TxtPrompt.BackColor = $CPanel
$TxtPrompt.ForeColor = $CInk
$TxtPrompt.BorderStyle = 'FixedSingle'
$TxtPrompt.Font = $FontBody
$Form.Controls.Add($TxtPrompt)

$BtnSend = New-HouseButton 'Send' 22 296
$Form.Controls.Add($BtnSend)

$LblReply = New-Object System.Windows.Forms.Label
$LblReply.Text = 'Reply'
$LblReply.ForeColor = $CDim
$LblReply.Location = New-Object System.Drawing.Point(22, 344)
$LblReply.AutoSize = $true
$Form.Controls.Add($LblReply)

$TxtReply = New-Object System.Windows.Forms.TextBox
$TxtReply.Location = New-Object System.Drawing.Point(22, 368)
$TxtReply.Size = New-Object System.Drawing.Size(716, 214)
$TxtReply.Anchor = 'Top, Bottom, Left, Right'
$TxtReply.Multiline = $true
$TxtReply.ReadOnly = $true
$TxtReply.ScrollBars = 'Vertical'
$TxtReply.WordWrap = $true
$TxtReply.BackColor = $CPanel
$TxtReply.ForeColor = $CInk
$TxtReply.BorderStyle = 'FixedSingle'
$TxtReply.Font = $FontBody
$TxtReply.Text = 'The reply appears here. This brain reasons out loud before it answers - that is normal, and the answer follows its thinking.'
$Form.Controls.Add($TxtReply)

$LblFoot = New-Object System.Windows.Forms.Label
$LblFoot.Text = 'Closing this window stops the server. Server log: ' + $LogOut
$LblFoot.Font = $FontSmall
$LblFoot.ForeColor = $CDim
$LblFoot.Location = New-Object System.Drawing.Point(22, 596)
$LblFoot.AutoSize = $true
$LblFoot.Anchor = 'Bottom, Left'
$Form.Controls.Add($LblFoot)

# ---------------- state -> window ----------------
function Set-State($NewState, $Note) {
    $script:State = $NewState
    switch ($NewState) {
        'stopped' {
            $LblStatus.Text = 'Status: stopped'
            $LblStatus.ForeColor = $CDim
            $BtnStart.Enabled = $true
            $BtnStop.Enabled = $false
            $BtnSend.Enabled = $false
        }
        'starting' {
            $LblStatus.Text = 'Status: starting - loading the model, this can take some minutes'
            $LblStatus.ForeColor = $CGold
            $BtnStart.Enabled = $false
            $BtnStop.Enabled = $true
            $BtnSend.Enabled = $false
        }
        'ready' {
            $LblStatus.Text = 'Status: ready'
            $LblStatus.ForeColor = $CTeal
            $BtnStart.Enabled = $false
            $BtnStop.Enabled = $true
            $BtnSend.Enabled = ($null -eq $script:SendJob)
        }
    }
    if ($Note) { $LblStatus.Text = 'Status: ' + $Note }
}

function Stop-Server {
    if ($script:ServerProc -and -not $script:ServerProc.HasExited) {
        try {
            Start-Process taskkill.exe -ArgumentList ('/PID ' + $script:ServerProc.Id + ' /T /F') -WindowStyle Hidden -Wait
        } catch { }
    }
    $script:ServerProc = $null
    Set-State 'stopped' $null
}

# ---------------- start / stop ----------------
$BtnStart.Add_Click({
    if ($script:State -ne 'stopped') { return }
    if (-not (Test-Path $VPy)) {
        Set-State 'stopped' ('seat not built at ' + $Root + ' - run build-kt-app.cmd first')
        return
    }
    if (-not (Test-Path $HfDir) -or -not (Test-Path $GgufDir)) {
        Set-State 'stopped' ('model files missing under ' + $Root + '\models - run build-kt-app.cmd first')
        return
    }
    # The proven configuration (the run-9 knock): these four env
    # switches ride into the server process by inheritance.
    $env:TORCHDYNAMO_DISABLE = '1'
    $env:KT_KERNEL_CPU_VARIANT = 'avx2'
    $env:KT_FORCE_SYNC_SUBMIT = '1'
    $env:SGLANG_KT_BYPASS_GPU_MOE = '1'
    $env:PYTHONUNBUFFERED = '1'
    $ArgLine = '-m sglang.launch_server' +
        ' --model-path "' + $HfDir + '"' +
        ' --served-model-name ' + $ModelName +
        ' --kt-weight-path "' + $GgufDir + '"' +
        ' --kt-method LLAMAFILE' +
        ' --kt-cpuinfer 8' +
        ' --kt-threadpool-count 1' +
        ' --kt-num-gpu-experts 0' +
        ' --kt-expert-placement-strategy uniform' +
        ' --attention-backend torch_native' +
        ' --disable-cuda-graph' +
        ' --host 127.0.0.1' +
        ' --port 30000'
    try {
        $script:ServerProc = Start-Process -FilePath $VPy -ArgumentList $ArgLine -PassThru -WindowStyle Hidden -RedirectStandardOutput $LogOut -RedirectStandardError $LogErr
    } catch {
        Set-State 'stopped' ('server would not start - ' + $_.Exception.Message)
        return
    }
    Set-State 'starting' $null
})

$BtnStop.Add_Click({
    Stop-Server
})

# ---------------- ask ----------------
$BtnSend.Add_Click({
    if ($script:State -ne 'ready') { return }
    if ($script:SendJob) { return }
    $PromptText = $TxtPrompt.Text.Trim()
    if (-not $PromptText) { return }
    $Body = @{
        model       = $ModelName
        messages    = @(
            @{ role = 'system'; content = 'Answer plainly and briefly, just the facts. Do not narrate your reasoning. Do not restate the question. No preamble.' },
            @{ role = 'user'; content = $PromptText }
        )
        max_tokens  = 4096
        temperature = 0.7
    }
    $Json = $Body | ConvertTo-Json -Depth 5
    $TxtReply.Text = 'Thinking...'
    $BtnSend.Enabled = $false
    $script:SendJob = Start-Job -ScriptBlock {
        param($Url, $JsonBody)
        try {
            $r = Invoke-RestMethod -Uri $Url -Method Post -ContentType 'application/json' -Body $JsonBody -TimeoutSec 1800
            [pscustomobject]@{ Ok = $true; Text = $r.choices[0].message.content }
        } catch {
            [pscustomobject]@{ Ok = $false; Text = $_.Exception.Message }
        }
    } -ArgumentList ($BaseUrl + '/v1/chat/completions'), $Json
})

# ---------------- the poll: readiness + send results ----------------
$Timer = New-Object System.Windows.Forms.Timer
$Timer.Interval = 2000
$Timer.Add_Tick({
    if ($script:State -eq 'starting') {
        if ($script:ServerProc -and $script:ServerProc.HasExited) {
            $script:ServerProc = $null
            Set-State 'stopped' ('server exited during start - read the server log: ' + $LogOut)
        } else {
            try {
                $m = Invoke-RestMethod -Uri ($BaseUrl + '/v1/models') -TimeoutSec 3
                if ($m -and $m.data -and $m.data[0].id) { Set-State 'ready' $null }
            } catch { }
        }
    }
    if ($script:SendJob) {
        if ($script:SendJob.State -eq 'Completed' -or $script:SendJob.State -eq 'Failed') {
            $Result = $null
            try { $Result = Receive-Job -Job $script:SendJob -ErrorAction Stop } catch { }
            Remove-Job -Job $script:SendJob -Force -ErrorAction SilentlyContinue
            $script:SendJob = $null
            if ($Result -and $Result.Ok) {
                $TxtReply.Text = $Result.Text
            } elseif ($Result) {
                $TxtReply.Text = 'The ask failed: ' + $Result.Text
            } else {
                $TxtReply.Text = 'The ask failed - no answer came back. The server log may say why: ' + $LogOut
            }
            if ($script:State -eq 'ready') { $BtnSend.Enabled = $true }
        }
    }
})
$Timer.Start()

$Form.Add_FormClosing({
    if ($script:SendJob) {
        try { Remove-Job -Job $script:SendJob -Force -ErrorAction SilentlyContinue } catch { }
        $script:SendJob = $null
    }
    if ($script:ServerProc -and -not $script:ServerProc.HasExited) {
        try {
            Start-Process taskkill.exe -ArgumentList ('/PID ' + $script:ServerProc.Id + ' /T /F') -WindowStyle Hidden -Wait
        } catch { }
    }
})

Set-State 'stopped' $null
[void]$Form.ShowDialog()
