Option Explicit

Dim files, launch, root, command, result
Set files = CreateObject("Scripting.FileSystemObject")
Set launch = CreateObject("WScript.Shell")
root = files.GetParentFolderName(WScript.ScriptFullName)
launch.CurrentDirectory = root
command = launch.ExpandEnvironmentStrings("%ComSpec%") & " /d /s /c " & _
          Chr(34) & Chr(34) & files.BuildPath(root, "Start-0712.cmd") & Chr(34) & " --hidden" & Chr(34)
result = launch.Run(command, 0, True)
If result <> 0 Then
    MsgBox "Could not start World of Warships 0.7.12." & vbCrLf & _
           files.BuildPath(root, "server\state\game-start.log"), vbExclamation, "World of Warships 0.7.12"
End If
WScript.Quit result
