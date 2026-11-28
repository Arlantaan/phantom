# Records the real "uplink cut" scene from the station console: click Internet uplink OFF on screen,
# a guest asks a question, the station's local AI answers. Nothing is staged or edited.
param([string]$Out = "$PSScriptRoot\clips\S05-the-cut-raw.mkv", [string]$Q = "How do I purify water to drink?")
Add-Type @'
using System; using System.Runtime.InteropServices;
public class M { [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern void mouse_event(int f,int x,int y,int d,int e);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c); }
'@
$h = (Get-Process chrome | ? MainWindowTitle -like "PHANTOM Station*" | select -First 1).MainWindowHandle
[M]::ShowWindow($h, 3) | Out-Null; [M]::SetForegroundWindow($h) | Out-Null
[M]::SetCursorPos(1300, 700); Start-Sleep 1
$ff = Start-Process ffmpeg -ArgumentList @("-hide_banner","-loglevel","error","-y","-f","gdigrab","-framerate","30",
  "-offset_x","260","-offset_y","122","-video_size","1660x908","-draw_mouse","1","-i","desktop",
  "-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p",$Out) -PassThru -WindowStyle Hidden
Start-Sleep 3
# move the pointer to the uplink switch and click it, like a person would
foreach ($i in 1..20) { [M]::SetCursorPos(1300 - $i * 30, 700 - $i * 20); Start-Sleep -Milliseconds 25 }
[M]::SetCursorPos(705, 300); Start-Sleep -Milliseconds 400
[M]::mouse_event(2, 0, 0, 0, 0); Start-Sleep -Milliseconds 80; [M]::mouse_event(4, 0, 0, 0, 0)
Start-Sleep 3
[M]::SetCursorPos(1300, 800)
$state = Invoke-RestMethod http://localhost:8080/node/state
"uplink after click: $($state.uplink)"
$body = @{ client = "guest-demo-01"; q = $Q } | ConvertTo-Json
$job = Invoke-RestMethod http://localhost:8080/v1/guest/ask -Method Post -ContentType application/json -Body $body
$t0 = Get-Date
do { $a = Invoke-RestMethod "http://localhost:8080/v1/answers/$($job.id)?wait=10" } while ($a.state -ne "answered" -and ((Get-Date) - $t0).TotalSeconds -lt 180)
"answered in {0:N1}s via {1} ({2})" -f ((Get-Date) - $t0).TotalSeconds, $a.route, $a.model
Start-Sleep 5
# stop ffmpeg cleanly
Stop-Process -Id $ff.Id -ErrorAction SilentlyContinue
$a.answer
