# Run at the repository root with Windows PowerShell. Builds media only.
param([Parameter(Mandatory)][guid]$GuestHardwareId)
$version = [guid]::NewGuid().ToString('N')
$ErrorActionPreference='Stop'
$fw="$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$root=(New-Item -ItemType Directory "artifacts/auralis-lab/build-$version").FullName
& "$fw\csc.exe" /nologo /platform:x64 /target:winexe "/out:$root\Auralis.exe" /r:System.Management.dll benchmarks\GuestPractice.cs benchmarks\GuestExplorer.cs
if($LASTEXITCODE){throw "Build failed"}
Set-Content "$root\guest.id" $GuestHardwareId.ToString() -Encoding ascii
$ErrorActionPreference='Stop'

$dest=Join-Path (Resolve-Path 'artifacts/auralis-lab').Path "practice-$version.iso"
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
foreach($n in 'guest.id','Auralis.exe'){
$stream=New-Object -ComObject ADODB.Stream
$stream.Type=1
$stream.Open()
$stream.LoadFromFile((Join-Path $root "$n"))
$disc.Root.AddFile("$n",$stream)
}
$result=$disc.CreateResultImage()
[LabDisc]::Write($result.ImageStream,$dest,([long]$result.TotalBlocks*$result.BlockSize))
Write-Output $dest
