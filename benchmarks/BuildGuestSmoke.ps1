param([Parameter(Mandatory)][string]$Python, [string]$SpeechPack, [switch]$Planner, [switch]$Transfer, [switch]$Browser, [switch]$Unseen,
      [ValidateSet("2b","4b")][string]$Size="2b", [uint32]$Seed, [switch]$Compact, [switch]$Fresh, [switch]$Challenge,
      [switch]$LiveBrowser, [switch]$Vision)
if($Vision){$Planner=$true}
if($Compact -or $Fresh -or $Challenge){$Unseen=$true}
if($Unseen){$Planner=$true}
$ErrorActionPreference="Stop"
$fw="$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$root=(New-Item -ItemType Directory -Force "$PWD\build\route").FullName
& $Python -I -B -S benchmarks\pack_guest.py
if($LASTEXITCODE){throw "Runtime packaging failed"}
& "$fw\csc.exe" /nologo /noconfig /r:System.dll /target:exe /platform:x64 /r:System.Management.dll /r:System.Core.dll /r:System.Web.Extensions.dll /r:Microsoft.CSharp.dll /r:System.Drawing.dll "/r:$fw\WPF\WindowsBase.dll" "/r:$fw\WPF\UIAutomationClient.dll" "/r:$fw\WPF\UIAutomationTypes.dll" "/out:$root\DesktopHost.exe" skyfall\DesktopHost.cs skyfall\DesktopElements.cs skyfall\DesktopActions.cs
if($LASTEXITCODE){throw "Build failed"}
& "$fw\csc.exe" /nologo /platform:x64 /r:System.Management.dll "/r:$fw\WPF\System.Speech.dll" "/out:$root\Probe.exe" benchmarks\GuestSmoke.cs
if($LASTEXITCODE){throw "Bootstrap failed"}
$dest="$PWD\build\route\probe-$([guid]::NewGuid().ToString('N')).iso"
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Runtime.InteropServices.ComTypes;
public class LabDisc {
 [System.Runtime.InteropServices.DllImport("shlwapi.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode,PreserveSig=false)]
 public static extern void SHCreateStreamOnFileEx(string path,uint mode,uint attrs,bool create,IStream template,out IStream result);
 public static IStream Open(string path) {
  IStream result;
  SHCreateStreamOnFileEx(path,32,0,false,null,out result);
  return result;
 }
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
$disc.FreeMediaBlocks=2200000
$disc.FileSystemsToCreate=if($Planner -and $Size -eq '4b'){4}else{3}
$disc.VolumeName='AURALIS'
$files=Get-Content "$root\manifest.txt"
$files += "DesktopHost.exe","Probe.exe"
$sources=@{}
if($Transfer -or $Browser -or $LiveBrowser){
    if($Planner -or $SpeechPack){throw "Select one smoke suite."}
    $sources['check.py']=(Resolve-Path benchmarks/guest_transfer.py).Path
    if($LiveBrowser){$sources['live.only']=(Resolve-Path benchmarks/GuestSmoke.cs).Path}
    if($Browser){$sources['browser.only']=(Resolve-Path benchmarks/GuestSmoke.cs).Path}
}
if($Planner){
    $lib=Join-Path (Split-Path (Get-Command ollama.exe).Source) 'lib/ollama'
    $model=Get-Content -Raw (Join-Path $env:OLLAMA_MODELS "manifests/registry.ollama.ai/library/qwen3.5/$Size") | ConvertFrom-Json
    if($Vision){
        if($Unseen){throw "Select one smoke suite."}
        $projector=$model.layers | Where-Object mediaType -eq 'application/vnd.ollama.image.projector'
        if($projector.digest -notmatch '^sha256:[a-f0-9]{64}$'){throw "Missing projector"}
        $sources['vision.gguf']=Join-Path $env:OLLAMA_MODELS ('blobs/'+$projector.digest.Replace(':','-'))
        if((Get-Item -LiteralPath $sources['vision.gguf']).Length -ne $projector.size){throw 'Incomplete projector'}
    }
    $weight=$model.layers | Where-Object mediaType -eq 'application/vnd.ollama.image.model'
    if($weight.digest -notmatch '^sha256:[a-f0-9]{64}$'){throw "Model missing"}
    $sources['model.gguf']=Join-Path $env:OLLAMA_MODELS ('blobs/'+$weight.digest.Replace(':','-'))
    if((Get-Item -LiteralPath $sources['model.gguf']).Length -ne $weight.size){throw 'Incomplete model'}
    foreach($runner in Get-ChildItem -LiteralPath $lib -File){
        if($runner.Extension -eq '.dll' -or $runner.Name -eq 'llama-server.exe'){
            $sources[$runner.Name]=$runner.FullName
        }
    }
    $sources['check.py']=(Resolve-Path benchmarks/guest_planner.py).Path
    $panel="benchmarks\GuestPanel.cs"
    if($Unseen){
        $panel="benchmarks\GuestChoices.cs"
        $sources['unseen.py']=(Resolve-Path benchmarks/guest_unseen.py).Path
        $settings=@{size=$Size;seed=$Seed;compact=[bool]$Compact;fresh=[bool]$Fresh;challenge=[bool]$Challenge}
        $settings | ConvertTo-Json | Set-Content "$root/trial.json" -Encoding Ascii
        $files += 'trial.json'
    }
    & "$fw\csc.exe" /nologo /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/out:$root\Panel.exe" $panel
    if($LASTEXITCODE){throw "Panel build failed"}
    $files += 'Panel.exe'
}
if($SpeechPack){
    $sources['parakeet_cpu.py']=(Resolve-Path skyfall/parakeet_cpu.py).Path
    foreach($name in 'tokens.txt','decoder.int8.onnx','encoder.int8.onnx','joiner.int8.onnx','sherpa_onnx_core-2.0.4-py3-none-win_amd64.whl','sherpa_onnx-2.0.4-cp314-cp314-win_amd64.whl'){
        $sources[$name]=(Resolve-Path -LiteralPath (Join-Path $SpeechPack $name)).Path
    }
}
$files += @($sources.Keys | Where-Object {$_ -notin $files})
$bytes=0
foreach($n in $files){
$source=if($sources.ContainsKey($n)){$sources[$n]}else{Join-Path $root $n}
$bytes+=(Get-Item -LiteralPath $source).Length
$stream=[LabDisc]::Open($source)
$disc.Root.AddFile("$n",$stream)
}
$result=$disc.CreateResultImage()
[LabDisc]::Write($result.ImageStream,$dest,([long]$result.TotalBlocks*$result.BlockSize))
if($bytes -lt 10MB -or (Get-Item -LiteralPath $dest).Length -lt $bytes){throw "Incomplete test disc"}
Write-Output $dest
