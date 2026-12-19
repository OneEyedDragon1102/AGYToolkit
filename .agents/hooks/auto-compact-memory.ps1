# Auto-compaction hook for tiered agent memory on PostToolUse (strictly emits {} per protojson contract)
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

if ([string]::IsNullOrWhiteSpace($inputJson)) {
    Write-Output "{}"
    exit 0
}

try {
    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
    $agentsDir = Split-Path -Parent $scriptDir
    $repoRoot = Split-Path -Parent $agentsDir
    $memDir = Join-Path $agentsDir "memory"
    $activeSessionPath = Join-Path $memDir "active-session.md"
    $decisionsPath = Join-Path $memDir "decisions.md"

    $needsCompaction = $false
    if (Test-Path $activeSessionPath) {
        $sessionSize = (Get-Item $activeSessionPath).Length
        if ($sessionSize -ge 870) {
            $needsCompaction = $true
        }
    }
    if (Test-Path $decisionsPath) {
        $decisionsSize = (Get-Item $decisionsPath).Length
        if ($decisionsSize -ge 2611) {
            $needsCompaction = $true
        }
    }

    if ($needsCompaction) {
        $cliCmd = Get-Command "agy-toolkit" -ErrorAction SilentlyContinue
        if ($cliCmd) {
            & $cliCmd.Source memory auto-compact "$repoRoot" --json 2>$null | Out-Null
        }
        else {
            $candidates = @()
            if ($env:VIRTUAL_ENV) {
                $candidates += (Join-Path $env:VIRTUAL_ENV "Scripts\agy-toolkit.exe")
                $candidates += (Join-Path $env:VIRTUAL_ENV "bin\agy-toolkit")
            }
            $candidates += (Join-Path $repoRoot ".venv\Scripts\agy-toolkit.exe")
            $candidates += (Join-Path $repoRoot ".venv\bin\agy-toolkit")

            $foundExe = $null
            foreach ($cand in $candidates) {
                if (Test-Path $cand) {
                    $foundExe = $cand
                    break
                }
            }

            if ($foundExe) {
                & $foundExe memory auto-compact "$repoRoot" --json 2>$null | Out-Null
            }
            else {
                $py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } elseif (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { $null }
                if ($py) {
                    $autoSrc = Join-Path $repoRoot "automation\src"
                    if (Test-Path $autoSrc) {
                        $env:PYTHONPATH = "$autoSrc;$env:PYTHONPATH"
                    }
                    & $py -m agy_toolkit memory auto-compact "$repoRoot" --json 2>$null | Out-Null
                }
            }
        }
    }

    Write-Output "{}"
}
catch {
    Write-Output "{}"
}
