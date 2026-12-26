[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$PythonHome,
  [Parameter(Mandatory=$true)][string]$GmatZip,
  [string]$OutputFolder = "dist\signpath-ci-build",
  [switch]$UsePreparedRuntime
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$out = [IO.Path]::GetFullPath((Join-Path $root $OutputFolder))
$dist = [IO.Path]::GetFullPath((Join-Path $root 'dist')) + [IO.Path]::DirectorySeparatorChar
if (!$out.StartsWith($dist,[StringComparison]::OrdinalIgnoreCase)) { throw 'OutputFolder must be under the repository dist folder' }
if (Test-Path -LiteralPath $out) { throw "Build output already exists: $out" }
$python = Join-Path (Resolve-Path -LiteralPath $PythonHome).Path 'python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Python executable missing' }
$version = & $python -I -B -c 'import sys,struct;print(".".join(map(str,sys.version_info[:3]))+" "+str(struct.calcsize("P")*8))'
if ($LASTEXITCODE -ne 0 -or $version -ne '3.13.5 64') { throw "Expected Python 3.13.5 x64; got $version" }
$expected = 'F7B00BDEB51E75F5F0A93380A97109F0505E75396F69A43CD5583C21F5FED9FC'
if ((Get-FileHash -LiteralPath $GmatZip -Algorithm SHA256).Hash -ne $expected) { throw 'GMAT R2026a Windows archive SHA256 mismatch' }

$stage = Join-Path $out 'Package'
New-Item -ItemType Directory -Path $stage -Force | Out-Null
$archive = Join-Path $out 'source.zip'
git -C $root archive --format=zip --output=$archive HEAD
if ($LASTEXITCODE -ne 0) { throw 'git archive failed' }
Expand-Archive -LiteralPath $archive -DestinationPath $stage
# Remove the old command launcher in the package only; the native launcher is the entry point.
$cmd = Join-Path $stage 'Start-OrbitLab.cmd'
if (Test-Path -LiteralPath $cmd) { Remove-Item -LiteralPath $cmd }
$runtime = Join-Path $stage 'runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
# Copy the supported CPython distribution, not the source repository's virtualenv.
$base = Split-Path $python -Parent
foreach ($f in (Get-ChildItem -LiteralPath $base -File | Where-Object { $_.Name -match '^(python.*\.(exe|dll)|vcruntime.*\.dll|LICENSE\.txt)$' })) {
  Copy-Item -LiteralPath $f.FullName -Destination $runtime
}
foreach ($name in @('DLLs','Lib','tcl')) {
  $source = Join-Path $base $name
  if (Test-Path -LiteralPath $source) { Copy-Item -LiteralPath $source -Destination $runtime -Recurse }
}
$site = Join-Path $runtime 'Lib\site-packages'
if (!$UsePreparedRuntime) {
  # Fresh CI dependencies; do not reuse any installed packages from the runner.
  # Removing only the explicitly resolved, newly staged site-packages directory.
  if (Test-Path -LiteralPath $site) {
    $resolved = (Resolve-Path -LiteralPath $site).Path
    $intended = [IO.Path]::GetFullPath((Join-Path $stage 'runtime\Lib\site-packages'))
    if ($resolved -ne $intended) { throw 'Unexpected staged site-packages path' }
    Remove-Item -LiteralPath $resolved -Recurse -Force
  }
  New-Item -ItemType Directory -Path $site -Force | Out-Null
  # proxy_tools==0.1.0 is distributed only as a source archive. Verify
  # the official PyPI archive and build its wheel before the wheel-only install.
  $wheelhouse = Join-Path $out 'wheelhouse'
  New-Item -ItemType Directory -Path $wheelhouse -Force | Out-Null
  $proxyArchive = Join-Path $out 'proxy_tools-0.1.0.tar.gz'
  $proxyUrl = 'https://files.pythonhosted.org/packages/f2/cf/77d3e19b7fabd03895caca7857ef51e4c409e0ca6b37ee6e9f7daa50b642/proxy_tools-0.1.0.tar.gz'
  Invoke-WebRequest -Uri $proxyUrl -OutFile $proxyArchive
  if ((Get-FileHash -LiteralPath $proxyArchive -Algorithm SHA256).Hash -ne 'CCB3751F529C047E2D8A58440D86B205303CF0FE8146F784D1CBCD94F0A28010') { throw 'proxy_tools source archive SHA256 mismatch' }
  & $python -m pip wheel --disable-pip-version-check --no-deps --wheel-dir $wheelhouse $proxyArchive
  if ($LASTEXITCODE -ne 0) { throw 'Pinned proxy_tools wheel build failed' }
  & $python -m pip install --disable-pip-version-check --only-binary=:all: --no-deps --find-links $wheelhouse --target $site -r (Join-Path $PSScriptRoot 'requirements-windows.lock.txt')
  if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
}
$gmat = Join-Path $stage 'tools\gmat'
New-Item -ItemType Directory -Path $gmat -Force | Out-Null
tar.exe -xf $GmatZip -C $gmat
if ($LASTEXITCODE -ne 0) { throw 'GMAT extraction failed' }
foreach ($relative in @('data\gravity\other','output')) {
    $directory = Join-Path $gmat $relative
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $directory 'OrbitLab-keep.txt'),'Preserves a required GMAT directory in the installer.')
}

Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'packaging_smoke.py') -Destination (Join-Path $stage 'scripts\packaging_smoke.py')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'AppxManifest.xml') -Destination (Join-Path $stage 'AppxManifest.xml')
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$exe = Join-Path $stage 'OrbitLab.exe'
& $csc /nologo /target:winexe /platform:x64 /reference:System.Windows.Forms.dll /out:$exe (Join-Path $PSScriptRoot 'Launcher.cs')
if ($LASTEXITCODE -ne 0) { throw 'Launcher build failed' }

Add-Type -AssemblyName System.Drawing
$asset = Join-Path $stage 'PackageAssets'
New-Item -ItemType Directory -Path $asset -Force | Out-Null
$logo = [System.Drawing.Image]::FromFile((Join-Path $stage 'UIUX\OrbitlabUI New\assets\orbitlab-logo.png'))
try {
    foreach ($n in @(44,50,150)) {
        $bmp = [System.Drawing.Bitmap]::new($n,$n)
        $gfx = [System.Drawing.Graphics]::FromImage($bmp)
        try {
            $gfx.Clear([System.Drawing.Color]::FromArgb(255,13,24,39))
            $gfx.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $scale = [Math]::Min(($n*0.88)/$logo.Width,($n*0.88)/$logo.Height)
            $w=[int]($logo.Width*$scale); $h=[int]($logo.Height*$scale)
            $gfx.DrawImage($logo,[int](($n-$w)/2),[int](($n-$h)/2),$w,$h)
            $bmp.Save((Join-Path $asset "Logo$n.png"),[System.Drawing.Imaging.ImageFormat]::Png)
        } finally { $gfx.Dispose(); $bmp.Dispose() }
    }
} finally { $logo.Dispose() }
$p = Start-Process -FilePath $exe -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
if ($p.ExitCode -ne 0) { throw 'Launcher/backend health test failed' }

# Test GMAT from the same staging directory, without hosted inference.
$env:PYTHONPATH = "$stage;$stage\phase4_backend;$stage\simulation_engine;$stage\tests"
$env:ORBITLAB_V3='1'; $env:ORBITLAB_LOCAL_BETA='1'; $env:ORBITLAB_DEMO_MODE='true'
$env:ORBITLAB_MINISTRAL_CANARY='0'; $env:ORBITLAB_ACCOUNT_GMAT_TEST='1'
$env:GMAT_PATH = Join-Path $gmat 'bin\GmatConsole.exe'
$env:ORBITLAB_RUN_DIR = Join-Path $env:LOCALAPPDATA 'OrbitLab-Packaging-Test\runs'
Push-Location $stage
try {
  & (Join-Path $runtime 'python.exe') -B -m unittest discover -s tests -v
  if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed' }
} finally { Pop-Location }
$makeappx = Get-ChildItem -LiteralPath "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Filter 'makeappx.exe' -Recurse | Where-Object { $_.Directory.Name -eq 'x64' } | Sort-Object FullName -Descending | Select-Object -First 1
if (!$makeappx) { throw 'Windows SDK MakeAppx not found' }
$msix = Join-Path $out 'OrbitLab-2.3.1-UNSIGNED.msix'
$packlog = Join-Path $out 'packaging.log'
& $makeappx.FullName pack /d $stage /p $msix *> $packlog
if ($LASTEXITCODE -ne 0) { Get-Content -LiteralPath $packlog -Tail 20; throw 'MSIX packaging failed' }
$sha = (Get-FileHash -LiteralPath $msix -Algorithm SHA256).Hash
[IO.File]::WriteAllText((Join-Path $out 'SHA256SUMS.txt'),"$sha  OrbitLab-2.3.1-UNSIGNED.msix`n")
git -C $root rev-parse HEAD
Get-Item -LiteralPath $msix | Format-List FullName,Length
