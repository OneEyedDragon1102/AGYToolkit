# Stop hook: enforces testing, review, and active-session memory updates before agent concludes turn
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

if ([string]::IsNullOrWhiteSpace($inputJson)) {
    Write-Output '{"decision": "allow"}'
    exit 0
}

try {
    $payload = $inputJson | ConvertFrom-Json
    if ($payload.continuationActive -eq $true) {
        Write-Output '{"decision": "allow"}'
        exit 0
    }
    if ($payload.terminationReason -and $payload.terminationReason -ne "NO_TOOL_CALL") {
        Write-Output '{"decision": "allow"}'
        exit 0
    }

    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
    $agentsDir = Split-Path -Parent $scriptDir
    $repoRoot = Split-Path -Parent $agentsDir
    $workDir = if ($payload.cwd) { $payload.cwd } else { $repoRoot }

    $gitStatus = (git -C $workDir status --porcelain 2>$null)
    if (-not $gitStatus) {
        Write-Output '{"decision": "allow"}'
        exit 0
    }

    $codeModified = $false
    foreach ($line in ($gitStatus -split "\r?\n")) {
        if ($line -match "\.(java|ts|tsx|js|jsx|py|go|rs|sql)$") {
            $codeModified = $true
            break
        }
    }

    if (-not $codeModified) {
        Write-Output '{"decision": "allow"}'
        exit 0
    }

    $missing = @()
    $activeSess = Join-Path $agentsDir "memory\active-session.md"
    if (Test-Path $activeSess) {
        $sessText = Get-Content -Path $activeSess -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
        if ($sessText -match "\*\*Active Goal\*\*:\s*None") {
            $missing += "update .agents/memory/active-session.md"
        }
    }

    if ($payload.transcriptPath -and (Test-Path $payload.transcriptPath)) {
        $lines = @(Get-Content -Path $payload.transcriptPath -Encoding UTF8 -ErrorAction SilentlyContinue)
        $lastCodeEditIdx = -1
        $lastTestIdx = -1
        $codeExtRegex = '\.(java|ts|tsx|js|jsx|py|go|rs|sql)$'
        $testCmdRegex = '(pytest|unittest|vitest|npm\s+.*test|mvn\s+.*test|go\s+test)'
        for ($i = 0; $i -lt $lines.Count; $i++) {
            $l = $lines[$i]
            if ([string]::IsNullOrWhiteSpace($l)) { continue }
            $entry = $null
            try { $entry = $l | ConvertFrom-Json -ErrorAction SilentlyContinue } catch { $entry = $null }
            if ($entry -and $entry.tool_calls) {
                foreach ($tc in $entry.tool_calls) {
                    if (($tc.name -eq "write_file" -or $tc.name -eq "edit_file") -and $tc.args -and $tc.args.Path) {
                        $p = ([string]$tc.args.Path).Trim('"')
                        if ($p -match $codeExtRegex) { $lastCodeEditIdx = $i }
                    }
                    elseif ($tc.name -eq "run_command" -and $tc.args -and $tc.args.CommandLine) {
                        if ([string]$tc.args.CommandLine -match $testCmdRegex) { $lastTestIdx = $i }
                    }
                }
            }
            elseif ($l -match '"Path"\s*:\s*"[^"]*\.(java|ts|tsx|js|jsx|py|go|rs|sql)"') {
                $lastCodeEditIdx = $i
            }
            elseif ($l -match '"name"\s*:\s*"run_command"' -and $l -match $testCmdRegex) {
                $lastTestIdx = $i
            }
        }
        if ($lastCodeEditIdx -ge 0 -and $lastTestIdx -lt $lastCodeEditIdx) {
            $missing += "run isolated tests after the final code edit"
        }
    }

    if ($missing.Count -gt 0) {
        $resp = @{
            decision = "continue"
            reason   = "AGYToolkit Stop Gate: Source code was modified. Before ending this turn, please: " + ($missing -join "; ") + "."
        }
        Write-Output ($resp | ConvertTo-Json -Compress)
        exit 0
    }

    Write-Output '{"decision": "allow"}'
}
catch {
    Write-Output '{"decision": "allow"}'
}
