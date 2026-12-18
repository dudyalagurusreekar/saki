Set fso = CreateObject("Scripting.FileSystemObject")
rootDir = fso.GetParentFolderName(WScript.ScriptFullName)
pywPath = fso.BuildPath(rootDir, "venv\Scripts\pythonw.exe")
scriptPath = fso.BuildPath(rootDir, "start_saki.py")
If Not fso.FileExists(pywPath) Then
    pywPath = "pythonw.exe"
End If
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = rootDir
sh.Run """" & pywPath & """ """ & scriptPath & """ --monitor", 0, False
