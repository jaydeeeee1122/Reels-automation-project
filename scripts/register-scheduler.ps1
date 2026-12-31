<#
.SYNOPSIS
  Registers (or inspects/unregisters) Windows Task Scheduler jobs for Fone Tech Edinburgh's
  10-Day Rapid Reels Testing Sprint (5 Reels/day in Europe/London GMT time):
    - Daily Publishing Slots (GMT / Europe/London):
        1. FoneTech-Sprint-0800 -> 08:00 (Morning Commute)
        2. FoneTech-Sprint-1230 -> 12:30 (Lunch Break)
        3. FoneTech-Sprint-1600 -> 16:00 (Late Afternoon)
        4. FoneTech-Sprint-1830 -> 18:30 (After-Work Scroll)
        5. FoneTech-Sprint-2100 -> 21:00 (Peak Evening Scroll)
      Command: `python scripts/publish-reels.py --count=1`
    - Sprint Analytics Checkpoints:
        6. FoneTech-Sprint-Day05-Winners -> Day 5 @ 22:00 GMT (`python scripts/analyze-winners.py`)
        7. FoneTech-Sprint-Day11-Winners -> Day 11 @ 10:00 GMT (`python scripts/analyze-winners.py`)

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\register-scheduler.ps1 -Register
  powershell -ExecutionPolicy Bypass -File scripts\register-scheduler.ps1 -Register -StartDate "2027-01-01"
  powershell -ExecutionPolicy Bypass -File scripts\register-scheduler.ps1 -Status
  powershell -ExecutionPolicy Bypass -File scripts\register-scheduler.ps1 -Unregister
#>

param(
    [switch]$Register,
    [switch]$Unregister,
    [switch]$Status,
    [string]$StartDate = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $ProjectRoot "logs"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
}

# Windows timezone ID for Europe/London (GMT / BST)
$UkTz = [System.TimeZoneInfo]::FindSystemTimeZoneById("GMT Standard Time")
if ([string]::IsNullOrWhiteSpace($StartDate)) {
    $UkNow = [System.TimeZoneInfo]::ConvertTimeFromUtc([datetime]::UtcNow, $UkTz)
    $StartDate = $UkNow.ToString("yyyy-MM-dd")
}

$PythonExe = (Get-Command python -ErrorAction Stop).Source

function Convert-UkTimeToLocal([string]$DateStr, [string]$TimeStr) {
    $UkDt = [datetime]::ParseExact("$DateStr $TimeStr", "yyyy-MM-dd HH:mm", $null)
    $UtcDt = [System.TimeZoneInfo]::ConvertTimeToUtc($UkDt, $UkTz)
    return $UtcDt.ToLocalTime()
}

$DailySlots = @(
    @{ Name = "FoneTech-Sprint-0800"; Time = "08:00"; Label = "Morning Commute" },
    @{ Name = "FoneTech-Sprint-1230"; Time = "12:30"; Label = "Lunch Break" },
    @{ Name = "FoneTech-Sprint-1600"; Time = "16:00"; Label = "Late Afternoon" },
    @{ Name = "FoneTech-Sprint-1830"; Time = "18:30"; Label = "After-Work Scroll" },
    @{ Name = "FoneTech-Sprint-2100"; Time = "21:00"; Label = "Peak Evening Scroll" }
)

$TaskNames = ($DailySlots | ForEach-Object { $_.Name }) + @(
    "FoneTech-Sprint-Day05-Winners",
    "FoneTech-Sprint-Day11-Winners"
)

if ($Unregister) {
    foreach ($Name in $TaskNames) {
        if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $Name -Confirm:$false
            Write-Host "Removed scheduled task: $Name"
        } else {
            Write-Host "Task not registered: $Name"
        }
    }
    exit 0
}

if ($Register) {
    $Day1 = [datetime]::ParseExact($StartDate, "yyyy-MM-dd", $null)
    $Day5Str = $Day1.AddDays(4).ToString("yyyy-MM-dd")
    $Day11Str = $Day1.AddDays(10).ToString("yyyy-MM-dd")

    $PublishArg = "/c `"cd /d `"$ProjectRoot`" && `"$PythonExe`" scripts\publish-reels.py --count=1 >> logs\publish.log 2>&1`""
    $AnalyzeArg = "/c `"cd /d `"$ProjectRoot`" && `"$PythonExe`" scripts\analyze-winners.py >> logs\analytics.log 2>&1`""

    $PublishAction = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $PublishArg -WorkingDirectory $ProjectRoot
    $AnalyzeAction = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $AnalyzeArg -WorkingDirectory $ProjectRoot
    $Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

    $NowLocal = Get-Date
    foreach ($Slot in $DailySlots) {
        $LocalTriggerTime = Convert-UkTimeToLocal -DateStr $StartDate -TimeStr $Slot.Time
        if ($LocalTriggerTime -le $NowLocal) {
            $LocalTriggerTime = $LocalTriggerTime.AddDays(1)
        }
        Register-ScheduledTask -TaskName $Slot.Name `
            -Action $PublishAction `
            -Trigger (New-ScheduledTaskTrigger -Daily -At $LocalTriggerTime) `
            -Settings $Settings `
            -Description ("Fone Tech Edinburgh 10-Day Sprint: Publish 1 pending Reel @ {0} Europe/London ({1})" -f $Slot.Time, $Slot.Label) `
            -Force | Out-Null
    }

    $Day5Local = Convert-UkTimeToLocal -DateStr $Day5Str -TimeStr "22:00"
    Register-ScheduledTask -TaskName "FoneTech-Sprint-Day05-Winners" `
        -Action $AnalyzeAction `
        -Trigger (New-ScheduledTaskTrigger -Once -At $Day5Local) `
        -Settings $Settings `
        -Description "Fone Tech Edinburgh Sprint Day 5 Mid-Sprint Winner Check ($Day5Str 22:00 Europe/London)" `
        -Force | Out-Null

    $Day11Local = Convert-UkTimeToLocal -DateStr $Day11Str -TimeStr "10:00"
    Register-ScheduledTask -TaskName "FoneTech-Sprint-Day11-Winners" `
        -Action $AnalyzeAction `
        -Trigger (New-ScheduledTaskTrigger -Once -At $Day11Local) `
        -Settings $Settings `
        -Description "Fone Tech Edinburgh Sprint Day 11 Full 50-Reel Winner Check ($Day11Str 10:00 Europe/London)" `
        -Force | Out-Null

    Write-Host "Registered 5x daily Edinburgh publishing tasks (08:00, 12:30, 16:00, 18:30, 21:00 Europe/London) + Day 5 ($Day5Str) & Day 11 ($Day11Str) winner analytics."
}

# Default or -Status: show current status of all 7 sprint tasks
Write-Host "=== Fone Tech Edinburgh 10-Day Sprint Scheduler (StartDate=$StartDate, TZ=Europe/London) ==="
foreach ($Name in $TaskNames) {
    $Task = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    if ($Task) {
        $Info = Get-ScheduledTaskInfo -TaskName $Name
        Write-Host ("[{0}] {1} | NextRun={2} | LastResult={3}" -f $Task.State, $Name, $Info.NextRunTime, $Info.LastTaskResult)
    } else {
        Write-Host ("[NOT REGISTERED] {0} (run with -Register after configuring .env)" -f $Name)
    }
}
