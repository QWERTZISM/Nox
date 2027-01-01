param([switch]$WithTools, [string]$MsysRoot = 'C:\msys64', [switch]$WithoutTools)
$ErrorActionPreference = 'Stop'
if ($WithTools -and $WithoutTools) { throw "Choose only one toolchain option." }
$root = Join-Path $env:LOCALAPPDATA 'Programs\Nox'
if (!(Test-Path "$PSScriptRoot\std\nui\nui.nx")) { throw 'Extract the whole Nox kit first.' }
if ((Test-Path "$root\nox.exe") -and !(Test-Path "$root\.nox-kit")) { throw "Existing command in $root" }
if (!$WithoutTools) {
    if (!(Test-Path "$MsysRoot\usr\bin\bash.exe")) {
        if ($MsysRoot -ne 'C:\msys64') { throw 'Set -MsysRoot to the installed MSYS2 directory.' }
        winget install --id MSYS2.MSYS2 --exact --source winget
        if ($LASTEXITCODE -ne 0) { throw 'Install MSYS2 and retry.' }
    }
    $bin = Join-Path $MsysRoot 'ucrt64\bin'
    $dll = Get-ChildItem "$bin\libLLVM*.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$dll -or !(Test-Path "$bin\gcc.exe")) {
        & "$MsysRoot\usr\bin\bash.exe" -lc 'pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-llvm mingw-w64-ucrt-x86_64-gcc'
        if ($LASTEXITCODE -ne 0) { throw 'Update MSYS2 with pacman -Syu, then retry.' }
        $dll = Get-ChildItem "$bin\libLLVM*.dll" | Select-Object -First 1
    }
    if (!$dll) { throw 'LLVM shared library missing from the UCRT64 toolchain.' }
    $env:NIX_LLVM_LIB = $dll.FullName
    $env:NIX_WINDOWS_CC = 'gcc'
    $env:Path = "$bin;$env:Path"
}
New-Item -ItemType Directory -Force -Path $root | Out-Null
foreach ($item in 'nxc-self.exe','nx','nx.cmd','tools','std','libc','LICENSE','NOTICE','KIT.md','NUI.md','STDLIB.md','LANGUAGE.md','kit-demo.nx','desktop') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $root -Recurse -Force
}
Copy-Item "$root\nxc-self.exe" "$root\nox.exe" -Force
& "$root\nox.exe" --version
if ($LASTEXITCODE) { throw 'Compiler failed to start' }
if (!$WithoutTools) {
    $work = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $work | Out-Null
    Copy-Item "$root\kit-demo.nx" $work
    Push-Location $work
    try {
        & "$root\nox.exe" build kit-demo.nx -o verify.exe
        if ($LASTEXITCODE) { throw 'Nox native link failed.' }
        $result = & .\verify.exe
        if ($LASTEXITCODE -or ($result -join ',') -ne 'true,true,nui-ok') { throw 'Nui test failed.' }
    } finally {
        Pop-Location
        Remove-Item -LiteralPath $work -Recurse -Force
    }
    [Environment]::SetEnvironmentVariable('NIX_LLVM_LIB',$env:NIX_LLVM_LIB,'User')
    [Environment]::SetEnvironmentVariable('NIX_WINDOWS_CC','gcc','User')
    $prior = [Environment]::GetEnvironmentVariable('Path','User')
    if (($prior -split ';') -notcontains $bin) {
        [Environment]::SetEnvironmentVariable('Path', ("$prior;$bin").TrimStart(';'), 'User')
    }
}
Set-Content "$root\.nox-kit" 'Nox user installation'
$userPath = [Environment]::GetEnvironmentVariable('Path','User')
if (($userPath -split ';') -notcontains $root) {
    [Environment]::SetEnvironmentVariable('Path', ("$userPath;$root").TrimStart(';'), 'User')
}
$env:Path = "$root;$env:Path"
Write-Host "Installed in $root. Open a new terminal and run nox --version."
