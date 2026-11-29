# Package the current Prettify preset with the matching Windows runtime.
[CmdletBinding()]
param([string]$RuntimeArchive)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$src = $PSScriptRoot
$packaging = Join-Path $src 'packaging'
$release = New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot 'release')
$temp = New-Item -ItemType Directory (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
$app = New-Item -ItemType Directory (Join-Path $temp 'TinyPedal-Prettify')
$utf8 = [Text.UTF8Encoding]::new($false)
try {
    if (!$RuntimeArchive) {
        $RuntimeArchive = Join-Path $temp 'upstream-windows.zip'
        Invoke-WebRequest 'https://github.com/TinyPedal/TinyPedal/releases/download/v2.53.0/TinyPedal-2.53.0-windows.zip' -OutFile $RuntimeArchive
    }
    if ((Get-FileHash -LiteralPath $RuntimeArchive).Hash -ne '276F60FC278E3C0411674C71BB0C6AE39554A14F4A303AA309EF27A01BCA959D') {
        throw 'Unexpected upstream runtime checksum'
    }
    $unpacked = Join-Path $temp 'upstream'
    [IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path $RuntimeArchive).Path, $unpacked)
    $runtime = Join-Path $unpacked 'TinyPedal'
    foreach ($item in 'tinypedal.exe','python38.dll','lib','platforms','mediaservice') {
        Copy-Item (Join-Path $runtime $item) $app -Recurse
    }
    foreach ($item in 'images','docs','LICENSE.txt','README.md','run.py','freeze_py2exe.py','requirements.txt','.gitmodules') {
        Copy-Item (Join-Path $src $item) $app -Recurse
    }
    Copy-Item (Join-Path $packaging 'brandlogo') $app -Recurse
    $sourceTree = (Resolve-Path (Join-Path $src 'tinypedal')).Path
    foreach ($file in Get-ChildItem $sourceTree -Recurse -File -Filter '*.py') {
        $target = Join-Path $app ('tinypedal' + $file.FullName.Substring($sourceTree.Length))
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $target
    }
    $settings = New-Item -ItemType Directory (Join-Path $app 'settings')
    foreach ($name in 'Prettify','brakes','brands','classes','compounds','heatmap') {
        Copy-Item (Join-Path $packaging "settings/$name.json") $settings
    }
    $profile = New-Item -ItemType Directory -Force (Join-Path $app 'profile/TinyPedal')
    [IO.File]::WriteAllText((Join-Path $profile 'config.json'), '{"application":{"check_for_updates_on_startup":false,"position_x":40,"position_y":40},"telemetry":{"api_name":"Le Mans Ultimate","enable_api_selection_from_preset":true}}', $utf8)
    $zip = [IO.Compression.ZipFile]::Open((Join-Path $app 'lib/library.zip'), 'Update')
    try {
        $zip.GetEntry('tinypedal/__init__.pyc').Delete()
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, (Join-Path $packaging 'bootstrap.py'), 'tinypedal/__init__.py') | Out-Null
    } finally { $zip.Dispose() }
    Copy-Item (Join-Path $packaging 'START-HERE.txt') $app
    $name = 'TinyPedal-Prettify-2.53.0-r6-Windows.zip'
    $archive = Join-Path $temp $name
    [IO.Compression.ZipFile]::CreateFromDirectory($app.FullName, $archive, 'Optimal', $true)
    Move-Item -LiteralPath $archive -Destination (Join-Path $release $name) -Force
    Get-FileHash (Join-Path $release $name)
} finally {
    if ($temp.Parent.FullName.TrimEnd('\') -eq [IO.Path]::GetTempPath().TrimEnd('\') -and $temp.Name -match '^[0-9a-f-]{36}$') {
        Remove-Item -LiteralPath $temp.FullName -Recurse -Force
    }
}
