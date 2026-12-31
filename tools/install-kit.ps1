$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\Nox'
if (!(Test-Path "$PSScriptRoot\std\nui\nui.nx")) { throw 'Extract the whole Nox kit first.' }
if ((Test-Path "$root\nox.exe") -and !(Test-Path "$root\.nox-kit")) { throw "Existing command in $root" }
New-Item -ItemType Directory -Force -Path $root | Out-Null
foreach ($item in 'nxc-self.exe','nx','nx.cmd','std','libc','LICENSE','NOTICE','KIT.md','NUI.md','STDLIB.md','LANGUAGE.md','kit-demo.nx') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $root -Recurse -Force
}
Copy-Item "$root\nxc-self.exe" "$root\nox.exe" -Force
& "$root\nox.exe" --version
if ($LASTEXITCODE) { throw 'Compiler failed to start' }
Set-Content "$root\.nox-kit" 'Nox user installation'
$userPath = [Environment]::GetEnvironmentVariable('Path','User')
if (($userPath -split ';') -notcontains $root) {
    [Environment]::SetEnvironmentVariable('Path', ("$userPath;$root").TrimStart(';'), 'User')
}
$env:Path = "$root;$env:Path"
Write-Host "Installed in $root. Open a new terminal and run nox --version."
