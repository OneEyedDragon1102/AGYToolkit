# SessionStart hook: injects workspace governance, git branch, and memory status
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

try {
    $payload = if ([string]::IsNullOrWhiteSpace($inputJson)) { $null } else { $inputJson | ConvertFrom-Json }
    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
    $agentsDir = Split-Path -Parent $scriptDir
    $repoRoot = Split-Path -Parent $agentsDir

    $wsPath = $repoRoot
    if ($payload -and $payload.workspacePaths -and $payload.workspacePaths.Count -gt 0 -and $payload.workspacePaths[0]) {
        $wsPath = $payload.workspacePaths[0]
    }

    $branch = (git -C $wsPath branch --show-current 2>$null)
    if (-not $branch) { $branch = "unknown" }

    $dirtyCount = ((git -C $wsPath status --porcelain 2>$null) | Measure-Object -Line).Lines

    $memDir = Join-Path $agentsDir "memory"
    $sessPath = Join-Path $memDir "active-session.md"
    $decPath = Join-Path $memDir "decisions.md"
    $sessBytes = if (Test-Path $sessPath) { (Get-Item $sessPath).Length } else { 0 }
    $decBytes = if (Test-Path $decPath) { (Get-Item $decPath).Length } else { 0 }

    $msg = "AGYToolkit Governance Active | Branch: $branch | Uncommitted files: $dirtyCount | Memory: active-session=${sessBytes}/1024B, decisions=${decBytes}/3072B. Mandatory protocol: (1) Run 'agy-toolkit doctor' before feature work; (2) Follow .agents/agents/orchestrator.md (register specialists via define_subagent and delegate via invoke_subagent instead of solo coding); (3) Read bound .agents/skills/*/SKILL.md files before TDD, review, security, and staging gates; (4) Never edit or commit directly on main."

    $out = @{
        injectSteps = @(
            @{
                systemMessage = @{
                    systemMessage = $msg
                }
            }
        )
    }
    Write-Output ($out | ConvertTo-Json -Depth 6 -Compress)
}
catch {
    Write-Output '{"injectSteps":[]}'
}
