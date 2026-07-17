# Install the comfyui skill into the current user's Claude Code skills directory.
$dest = Join-Path $env:USERPROFILE ".claude\skills\comfyui"
$src = Join-Path $PSScriptRoot "skill"
if (-not (Test-Path $src)) { Write-Error "skill/ directory not found next to install.ps1"; exit 1 }
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item "$src\*" $dest -Recurse -Force
Write-Host "Installed to $dest"
Write-Host "Next: edit $dest\SKILL.md (环境表) and the path constants in scripts\*.py to match your machine."
