# Auto-like: pressiona a tecla L em loop (ex.: live)
# Funciona no Windows SEM Python.
#
# Como usar:
#   1. Clique com o botao direito neste arquivo -> "Executar com PowerShell"
#      OU abra PowerShell e rode:
#         powershell -ExecutionPolicy Bypass -File .\auto_like_L.ps1
#   2. Em 3 segundos foque a janela da live
#   3. Pare com F8 (ou ESC / Ctrl+C)
#
# Intervalo mais lento (0.20s):
#   powershell -ExecutionPolicy Bypass -File .\auto_like_L.ps1 -Interval 0.20

param(
    [double]$Interval = 0.12,
    [int]$Countdown = 3
)

if ($Interval -lt 0.05) { $Interval = 0.05 }
if ($Countdown -lt 0) { $Countdown = 0 }

Add-Type @"
using System;
using System.Runtime.InteropServices;

public static class AutoLikeKeys {
    public const int INPUT_KEYBOARD = 1;
    public const uint KEYEVENTF_KEYUP = 0x0002;
    public const ushort VK_L = 0x4C;
    public const ushort VK_F8 = 0x77;
    public const ushort VK_ESCAPE = 0x1B;

    [StructLayout(LayoutKind.Sequential)]
    public struct KEYBDINPUT {
        public ushort wVk;
        public ushort wScan;
        public uint dwFlags;
        public uint time;
        public IntPtr dwExtraInfo;
    }

    [StructLayout(LayoutKind.Explicit)]
    public struct INPUT {
        [FieldOffset(0)] public int type;
        [FieldOffset(8)] public KEYBDINPUT ki;
    }

    [DllImport("user32.dll", SetLastError = true)]
    public static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);

    [DllImport("user32.dll")]
    public static extern short GetAsyncKeyState(int vKey);

    public static void TapL() {
        INPUT[] inputs = new INPUT[2];
        inputs[0].type = INPUT_KEYBOARD;
        inputs[0].ki.wVk = VK_L;
        inputs[1].type = INPUT_KEYBOARD;
        inputs[1].ki.wVk = VK_L;
        inputs[1].ki.dwFlags = KEYEVENTF_KEYUP;
        SendInput(2, inputs, Marshal.SizeOf(typeof(INPUT)));
    }

    public static bool IsDown(ushort vk) {
        return (GetAsyncKeyState((int)vk) & 0x8000) != 0;
    }
}
"@

Write-Host "=================================================="
Write-Host " AUTO-LIKE  (tecla L)  — PowerShell"
Write-Host "=================================================="
Write-Host (" Intervalo: {0:N2}s" -f $Interval)
Write-Host " Pare com: F8  ou  ESC  ou  Ctrl+C"
Write-Host "=================================================="

for ($i = $Countdown; $i -gt 0; $i--) {
    Write-Host " Comecando em $i... foque a live agora"
    Start-Sleep -Seconds 1
}

Write-Host " Rodando... (F8 / ESC para parar)"
$count = 0

try {
    while ($true) {
        if ([AutoLikeKeys]::IsDown([AutoLikeKeys]::VK_F8) -or [AutoLikeKeys]::IsDown([AutoLikeKeys]::VK_ESCAPE)) {
            Write-Host ""
            Write-Host " Atalho de parada detectado."
            break
        }

        [AutoLikeKeys]::TapL()
        $count++
        if (($count % 25) -eq 0) {
            Write-Host ("  {0} curtidas enviadas..." -f $count)
        }

        $waited = 0.0
        $step = 0.03
        while ($waited -lt $Interval) {
            if ([AutoLikeKeys]::IsDown([AutoLikeKeys]::VK_F8) -or [AutoLikeKeys]::IsDown([AutoLikeKeys]::VK_ESCAPE)) {
                Write-Host ""
                Write-Host " Atalho de parada detectado."
                Write-Host (" Total: {0} pressionamentos de L." -f $count)
                exit 0
            }
            Start-Sleep -Milliseconds ([int]($step * 1000))
            $waited += $step
        }
    }
}
catch {
    Write-Host ""
    Write-Host " Encerrado."
}

Write-Host (" Total: {0} pressionamentos de L." -f $count)
