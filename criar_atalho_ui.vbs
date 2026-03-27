Option Explicit

Dim fso, shell, base, iconPath, targetPath, workDir, desktop, linkPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

base = fso.GetParentFolderName(WScript.ScriptFullName)
workDir = base
targetPath = base & "\run_ui.pyw"
iconPath = base & "\assets\robo_opcoes_binarias.ico"

If Not fso.FileExists(targetPath) Then
  WScript.Echo "Arquivo não encontrado: " & targetPath
  WScript.Quit 1
End If

desktop = shell.SpecialFolders("Desktop")
linkPath = desktop & "\Robo OB.lnk"

Dim link
Set link = shell.CreateShortcut(linkPath)
link.TargetPath = targetPath
link.WorkingDirectory = workDir
If fso.FileExists(iconPath) Then
  link.IconLocation = iconPath
End If
link.Save

WScript.Echo "Atalho criado na área de trabalho: " & linkPath
