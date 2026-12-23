Option Explicit
Dim WshShell, fso, strDir, pyPortable, pyVenv, pyExe, envProc, url, i, isReady, pyTestCmd
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strDir

url = "http://127.0.0.1:8765"
pyTestCmd = "import fastapi, uvicorn, pydantic, httpx, PIL, lz4.block, zstandard, openpyxl, python_multipart"

Set envProc = WshShell.Environment("Process")
envProc("PYTHONUTF8") = "1"
envProc("PYTHONIOENCODING") = "utf-8"
envProc("PYTHONDONTWRITEBYTECODE") = "1"

Function CheckHealth(targetUrl)
    On Error Resume Next
    Dim http
    Set http = CreateObject("WinHttp.WinHttpRequest.5.1")
    http.SetTimeouts 1000, 1000, 1000, 1000
    http.Open "GET", targetUrl & "/api/health", False
    http.Send
    If Err.Number = 0 And http.Status = 200 Then
        CheckHealth = True
    Else
        CheckHealth = False
    End If
    Err.Clear
    On Error GoTo 0
End Function

Function TestPythonExe(exePath)
    On Error Resume Next
    Dim rc
    If Not fso.FileExists(exePath) Then
        TestPythonExe = False
        Exit Function
    End If
    rc = WshShell.Run("""" & exePath & """ -c """ & pyTestCmd & """", 0, True)
    If Err.Number = 0 And rc = 0 Then
        TestPythonExe = True
    Else
        TestPythonExe = False
    End If
    Err.Clear
    On Error GoTo 0
End Function

Sub OpenBrowser(targetUrl)
    Dim candidates, c
    candidates = Array( _
        WshShell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"), _
        WshShell.ExpandEnvironmentStrings("%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"), _
        WshShell.ExpandEnvironmentStrings("%ProgramFiles%\Google\Chrome\Application\chrome.exe"), _
        WshShell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"), _
        WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe") _
    )
    For Each c In candidates
        If fso.FileExists(c) Then
            WshShell.Run """" & c & """ --app=" & targetUrl & " --window-size=1440,900 --disable-features=Translate,TranslateUI", 1, False
            Exit Sub
        End If
    Next
    WshShell.Run targetUrl, 1, False
End Sub

If CheckHealth(url) Then
    OpenBrowser url
    WScript.Quit 0
End If

pyPortable = strDir & "\runtime\python\python.exe"
pyVenv = strDir & "\.venv\Scripts\python.exe"
pyExe = ""

If TestPythonExe(pyPortable) Then
    pyExe = pyPortable
ElseIf fso.FileExists(pyPortable) Then
    ' Unblock freshly extracted zip files once, then re-test
    WshShell.Run "powershell -NoProfile -ExecutionPolicy Bypass -Command ""Get-ChildItem -LiteralPath '" & Replace(strDir, "'", "''") & "\runtime' -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue""", 0, True
    If TestPythonExe(pyPortable) Then
        pyExe = pyPortable
    End If
End If

If pyExe = "" Then
    If TestPythonExe(pyVenv) Then
        pyExe = pyVenv
    End If
End If

If pyExe = "" Then
    ' No valid runtime yet -> delegate to visible .bat for 1-time auto-setup
    WshShell.Run """" & strDir & "\Start_BG3_VietHoa_Studio.bat""", 1, False
    WScript.Quit 0
End If

If fso.FileExists(strDir & "\backend\run_server.py") Then
    WshShell.Run """" & pyExe & """ -m backend.run_server", 0, False
Else
    WshShell.Run """" & pyExe & """ -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --log-level warning", 0, False
End If

isReady = False
For i = 1 To 80
    WScript.Sleep 300
    If CheckHealth(url) Then
        isReady = True
        Exit For
    End If
Next

If isReady Then
    OpenBrowser url
Else
    WshShell.Run """" & strDir & "\Start_BG3_VietHoa_Studio.bat""", 1, False
End If
