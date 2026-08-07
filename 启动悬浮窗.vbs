' 双击运行：无控制台窗口启动 Kimi 用量悬浮窗
' 如需开机自启，把本文件的快捷方式放到 shell:startup
Set ws = CreateObject("Wscript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
ws.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
ws.Run """dist\KimiUsageWidget.exe""", 0, False
