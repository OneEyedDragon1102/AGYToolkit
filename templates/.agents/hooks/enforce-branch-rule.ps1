# Enforces branch isolation (no commits/pushes on main) and selective staging (no git add . / -A)
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

if ([string]::IsNullOrWhiteSpace($inputJson)) {
    Write-Output '{"decision": "allow"}'
    exit 0
}

try {
    $payload = $inputJson | ConvertFrom-Json
    $toolName = $payload.toolCall.name
    $args = $payload.toolCall.args

    if ($toolName -eq "run_command" -and $args.CommandLine) {
        $cmd = $args.CommandLine.Trim()

        # Resolve git working directory from -C <dir> or payload.cwd
        $workDir = if ($payload.cwd) { $payload.cwd } else { (Get-Location).Path }
        if ($cmd -match "git\s+-C\s+`"([^`"]+)`"" -or $cmd -match "git\s+-C\s+([^\s;]+)") {
            $candidate = $matches[1]
            if (Test-Path $candidate) {
                $workDir = $candidate
            }
        }

        # 1. Selective Stager enforcement: block blanket git add . / -A / --all
        if ($cmd -match "git\s+(?:-C\s+\S+\s+)?add\s+(?:[^\r\n;|&]*\s)?(\.(?:\s|$|[;|&])|-A(?:\s|$|[;|&])|--all(?:\s|$|[;|&]))") {
            $response = @{
                decision = "deny"
                reason   = "Selective Stager Violation: Blanket 'git add .' or 'git add -A' is forbidden. Stage verified files explicitly by path."
            }
            Write-Output ($response | ConvertTo-Json -Compress)
            exit 0
        }

        # 2. Branch Rule: block direct commits or pushes to main/master
        if ($cmd -match "git\s+(?:-C\s+\S+\s+)?commit" -or $cmd -match "git\s+(?:-C\s+\S+\s+)?push\s+.*(?:\bmain\b|\bmaster\b)") {
            $currentBranch = (git -C $workDir branch --show-current 2>$null)
            if ($currentBranch -eq "main" -or $currentBranch -eq "master") {
                $response = @{
                    decision = "deny"
                    reason   = "Branch Rule Violation: Direct commits or pushes to '$currentBranch' are strictly forbidden. Switch to a feature branch (feature/<name>)."
                }
                Write-Output ($response | ConvertTo-Json -Compress)
                exit 0
            }
        }
    }

    Write-Output '{"decision": "allow"}'
}
catch {
    Write-Output '{"decision": "allow"}'
}
