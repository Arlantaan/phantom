# Records real station-console scenes. Every answer is live from the station; nothing is staged.
#   record_console.ps1 cut      S05: click Internet uplink OFF, ask a fresh question, local AI answers
#   record_console.ps1 shared   S09: ask an already-answered question in other words -> Shared answer, then the ledger
param([Parameter(Mandatory)][ValidateSet("cut", "shared")][string]$Scene)
$ErrorActionPreference = "Stop"
$base = "http://localhost:8080"
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System; using System.Runtime.InteropServices;
public class M3 { [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
 [DllImport("user32.dll")] public static extern void mouse_event(int f,int x,int y,int d,int e);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c);
 public struct POINT { public int X; public int Y; } }
'@
function Move-To($x, $y) {
    $p = New-Object M3+POINT; [M3]::GetCursorPos([ref]$p) | Out-Null
    foreach ($i in 1..25) { $k = $i / 25; $e = 1 - [math]::Pow(1 - $k, 3)
        [M3]::SetCursorPos([int]($p.X + ($x - $p.X) * $e), [int]($p.Y + ($y - $p.Y) * $e)) | Out-Null; Start-Sleep -Milliseconds 18 }
}
function Click-At($x, $y) { Move-To $x $y; Start-Sleep -Milliseconds 250; [M3]::mouse_event(2,0,0,0,0); Start-Sleep -Milliseconds 70; [M3]::mouse_event(4,0,0,0,0) }
function Type-Text($s) { foreach ($c in $s.ToCharArray()) { [System.Windows.Forms.SendKeys]::SendWait(($c -replace '([+^%~(){}\[\]])', '{$1}')); Start-Sleep -Milliseconds (45 + (Get-Random 50)) } }
function Wait-Answered($q) {
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt 180) {
        $j = (Invoke-RestMethod "$base/node/state").jobs | ? { $_.question -eq $q } | select -First 1
        if ($j -and $j.state -eq "answered") { return $j }
        Start-Sleep -Milliseconds 300
    }
    throw "no answer in 180 s"
}
function Start-Rec($out) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo "ffmpeg"
    $psi.Arguments = "-hide_banner -loglevel error -y -f gdigrab -framerate 30 -offset_x 260 -offset_y 122 -video_size 1660x908 -draw_mouse 1 -i desktop -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p `"$out`""
    $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.CreateNoWindow = $true
    [System.Diagnostics.Process]::Start($psi)
}
function Stop-Rec($p) { $p.StandardInput.Write("q"); $p.StandardInput.Close(); $p.WaitForExit(20000) | Out-Null }

$h = (Get-Process chrome | ? MainWindowTitle -like "PHANTOM Station*" | select -First 1).MainWindowHandle
[M3]::ShowWindow($h, 3) | Out-Null; [M3]::SetForegroundWindow($h) | Out-Null; Start-Sleep 1
$clips = Join-Path $PSScriptRoot "clips"

if ($Scene -eq "cut") {
    Invoke-RestMethod "$base/node/uplink" -Method Post -ContentType application/json -Body '{"on":true}' | Out-Null
    Click-At 60 244; Move-To 1300 760; Start-Sleep 2           # Live page, uplink ON
    $q = "What should I do for a bee sting?"
    $rec = Start-Rec "$clips\S05-the-cut.mp4"; Start-Sleep 2
    Click-At 705 300; Start-Sleep 2.5                           # Internet uplink OFF, on camera
    "uplink now: $((Invoke-RestMethod "$base/node/state").uplink)"
    Click-At 90 203; Start-Sleep 1.2                            # New test chat
    Click-At 1000 965; Type-Text $q; Start-Sleep 0.3; [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
    $t0 = Get-Date; Move-To 1700 600
    $j = Wait-Answered $q
    "answered in {0:N1} s via {1} ({2})" -f ((Get-Date) - $t0).TotalSeconds, $j.route, $j.model
    Start-Sleep 5; Stop-Rec $rec
}
else {
    $q = "Hi, how do I purify water to drink please"
    Click-At 90 203; Move-To 1300 700; Start-Sleep 1.5          # New test chat
    $rec = Start-Rec "$clips\S09-shared.mp4"; Start-Sleep 1.5
    Click-At 1000 965; Type-Text $q; Start-Sleep 0.3; [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
    $t0 = Get-Date; Move-To 1700 600
    $j = Wait-Answered $q
    "answered in {0:N2} s via {1} (same as {2})" -f ((Get-Date) - $t0).TotalSeconds, $j.route, $j.same_as
    Start-Sleep 4
    Click-At 100 285; Move-To 1700 700; Start-Sleep 6           # Activity & ledger
    Stop-Rec $rec
}


