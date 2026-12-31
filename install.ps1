# Nox Bootstrap Windows installer -- UNVERIFIED ON NATIVE WINDOWS.
#
# Item 23: the compiler itself now cross-builds with mingw
# (make windows-driver) and runs under Wine 9.0 (version/check/
# ir verified; build needs libLLVM.dll beside the exe). No
# native Windows machine has run this script yet; treat it as a
# draft until a native smoke test passes. Place the Windows kit
# contents (nxc-self.exe, nixc.exe, nx, nx.cmd, std\, libc\)
# beside this script, plus libLLVM.dll from an LLVM Windows
# release, then run it from PowerShell. Python 3.11+ is required
# for the nx launcher.
$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Nox"
foreach ($name in @("nxc-self.exe", "nx", "nx.cmd", "std", "libc")) {
    if (-not (Test-Path (Join-Path $Source $name))) {
        throw "missing $name beside install.ps1; unpack the Windows kit first"
    }
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ is required for the nx launcher"
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
foreach ($name in @("nxc-self.exe", "nixc.exe", "nx", "nx.cmd",
                    "libLLVM.dll", "libwinpthread-1.dll")) {
    $item = Join-Path $Source $name
    if (Test-Path $item) { Copy-Item $item $Dest -Force }
}
foreach ($name in @("std", "libc")) {
    $target = Join-Path $Dest $name
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    Copy-Item (Join-Path $Source $name) $Dest -Recurse -Force
}
$Path = [Environment]::GetEnvironmentVariable("Path", "User")
if (($Path -split ";") -notcontains $Dest) {
    [Environment]::SetEnvironmentVariable("Path", "$Path;$Dest", "User")
    Write-Host "added $Dest to your user PATH (restart the shell)"
}
if (-not (Test-Path (Join-Path $Dest "libLLVM.dll"))) {
    Write-Host "note: place libLLVM.dll beside nxc-self.exe (or set NIX_LLVM_LIB) to enable build/obj; check/ir work without it"
}
Write-Host "installed Nox Bootstrap driver to $Dest (unverified-on-native)"
