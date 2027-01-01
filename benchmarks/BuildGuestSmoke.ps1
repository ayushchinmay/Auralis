param([Parameter(Mandatory)][string]$Python)
$ErrorActionPreference="Stop"
$fw="$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$root=(New-Item -ItemType Directory -Force "$PWD\build\route").FullName
& $Python -I -B -S benchmarks\pack_guest.py
if($LASTEXITCODE){throw "Runtime packaging failed"}
& "$fw\csc.exe" /nologo /noconfig /r:System.dll /target:exe /platform:x64 /r:System.Management.dll /r:System.Core.dll /r:System.Web.Extensions.dll /r:Microsoft.CSharp.dll /r:System.Drawing.dll "/r:$fw\WPF\WindowsBase.dll" "/r:$fw\WPF\UIAutomationClient.dll" "/r:$fw\WPF\UIAutomationTypes.dll" "/out:$root\DesktopHost.exe" skyfall\DesktopHost.cs skyfall\DesktopElements.cs skyfall\DesktopActions.cs
if($LASTEXITCODE){throw "Build failed"}
& "$fw\csc.exe" /nologo /platform:x64 /r:System.Management.dll "/out:$root\Probe.exe" benchmarks\GuestSmoke.cs
if($LASTEXITCODE){throw "Bootstrap failed"}
$dest="$PWD\build\route\probe-$([guid]::NewGuid().ToString('N')).iso"
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Runtime.InteropServices.ComTypes;
public class LabDisc {
 public static void Write(object source, string path, long size) {
  IStream stream = (IStream)source;
  byte[] buffer = new byte[2048];
  using(var file = new FileStream(path,FileMode.CreateNew,FileAccess.Write)) {
   for(long n=0;n<size;n+=2048) {
    stream.Read(buffer,2048,IntPtr.Zero);
    file.Write(buffer,0,2048);
   }
  }
 }
}
'@
$disc=New-Object -ComObject IMAPI2FS.MsftFileSystemImage
$disc.FileSystemsToCreate=3
$disc.VolumeName='AURALIS'
$files=Get-Content "$root\manifest.txt"
$files += "DesktopHost.exe","Probe.exe"
$bytes=0
foreach($n in $files){
$bytes+=(Get-Item -LiteralPath (Join-Path $root $n)).Length
$stream=New-Object -ComObject ADODB.Stream
$stream.Type=1
$stream.Open()
$stream.LoadFromFile((Join-Path $root "$n"))
$disc.Root.AddFile("$n",$stream)
}
$result=$disc.CreateResultImage()
[LabDisc]::Write($result.ImageStream,$dest,([long]$result.TotalBlocks*$result.BlockSize))
if($bytes -lt 10MB -or (Get-Item -LiteralPath $dest).Length -lt $bytes){throw "Incomplete test disc"}
Write-Output $dest
