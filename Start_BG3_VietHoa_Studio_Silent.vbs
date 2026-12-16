Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strDir
WshShell.Run """" & strDir & "\.venv\Scripts\python.exe"" -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --log-level warning", 0, False
WScript.Sleep 1800
WshShell.Run "msedge --app=http://127.0.0.1:8765 --window-size=1440,900", 1, False
