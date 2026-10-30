Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
root = files.GetParentFolderName(WScript.ScriptFullName)
program = root & "\dist\II\II.exe"
If files.FileExists(program) Then
    shell.CurrentDirectory = root & "\dist\II"
    shell.Run """" & program & """", 1, False
Else
    MsgBox "II.exe 가 아직 없습니다." & vbCrLf & "build_windows.bat 를 한 번 실행하면 dist\II\II.exe 가 만들어집니다.", 48, "II"
End If
