# Plan Approval & Branch Protection Gate for write_file / edit_file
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

    if ($toolName -eq "write_file" -or $toolName -eq "edit_file") {
        $path = $args.Path
        if (-not $path) {
            Write-Output '{"decision": "allow"}'
            exit 0
        }

        # Exempt documentation, tests (test/ or tests/), .agents/, .gitignore, and config templates
        if ($path -match "\.md$" -or
            $path -match "([/\\]|^)tests?([/\\]|$)" -or
            $path -match "\.test\.[a-zA-Z]+$" -or
            $path -match "\.spec\.[a-zA-Z]+$" -or
            $path -match "Test\.java$" -or
            $path -match "_test\.go$" -or
            $path -match "\.agents([/\\]|$)" -or
            $path -match "\.gitignore$" -or
            $path -match "\.env\.(example|template|sample)$") {
            Write-Output '{"decision": "allow"}'
            exit 0
        }

        $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
        $agentsDir = Split-Path -Parent $scriptDir
        $repoRoot = Split-Path -Parent $agentsDir

        $workDir = if ($payload.cwd) { $payload.cwd } else { $repoRoot }
        $gitDir = $workDir
        if ([System.IO.Path]::IsPathRooted($path)) {
            $parentDir = Split-Path -Parent $path
            if ($parentDir -and (Test-Path $parentDir)) {
                $gitDir = $parentDir
            }
        }

        # 1. Branch protection: never edit production code directly on main/master
        $currentBranch = (git -C $gitDir branch --show-current 2>$null)
        if ($currentBranch -eq "main" -or $currentBranch -eq "master") {
            $resp = @{
                decision = "deny"
                reason   = "Branch Rule Violation: Production code edits are forbidden on '$currentBranch'. Switch to a feature/<name> branch first."
            }
            Write-Output ($resp | ConvertTo-Json -Compress)
            exit 0
        }

        # 2. Plan-Approval Gate verification
        $flagPath = Join-Path $agentsDir "memory\plan-approved.flag"
        $hasApproval = Test-Path $flagPath

        if (-not $hasApproval -and $payload.artifactDirectoryPath) {
            $planPath = Join-Path $payload.artifactDirectoryPath "implementation_plan.md"
            if (Test-Path $planPath) {
                if ($payload.transcriptPath -and (Test-Path $payload.transcriptPath)) {
                    $txContent = Get-Content -Path $payload.transcriptPath -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
                    if ($txContent -match "\[Approved\]\s+implementation_plan\.md") {
                        $hasApproval = $true
                    }
                }
            }
        }

        if (-not $hasApproval) {
            $resp = @{
                decision = "deny"
                reason   = "Plan-Approval Gate: No approved implementation plan detected for editing '$path'. Author implementation_plan.md and obtain explicit user approval ([Approved]) or set .agents/memory/plan-approved.flag before modifying production code."
            }
            Write-Output ($resp | ConvertTo-Json -Compress)
            exit 0
        }
    }

    Write-Output '{"decision": "allow"}'
}
catch {
    Write-Output '{"decision": "allow"}'
}
