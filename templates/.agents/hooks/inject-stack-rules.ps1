# PreInvocation hook: injects file-triggered stack rules once per touched stack per conversation
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

if ([string]::IsNullOrWhiteSpace($inputJson)) {
    Write-Output '{"injectSteps":[],"terminationBehavior":""}'
    exit 0
}

try {
    $payload = $inputJson | ConvertFrom-Json
    if (-not $payload.artifactDirectoryPath) {
        Write-Output '{"injectSteps":[],"terminationBehavior":""}'
        exit 0
    }

    $scratchDir = Join-Path $payload.artifactDirectoryPath "scratch"
    $touchedFile = Join-Path $scratchDir ".touched_stacks.json"
    if (-not (Test-Path $touchedFile)) {
        Write-Output '{"injectSteps":[],"terminationBehavior":""}'
        exit 0
    }

    $rawTouched = Get-Content -Path $touchedFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
    if (-not $rawTouched) {
        Write-Output '{"injectSteps":[],"terminationBehavior":""}'
        exit 0
    }
    $touchedStacks = @($rawTouched | ConvertFrom-Json -ErrorAction SilentlyContinue)

    $stateFile = Join-Path $scratchDir ".hook_state.json"
    $injected = @()
    if (Test-Path $stateFile) {
        $rawState = Get-Content -Path $stateFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
        if ($rawState) {
            $parsedState = $rawState | ConvertFrom-Json -ErrorAction SilentlyContinue
            if ($parsedState) { $injected = @($parsedState) }
        }
    }

    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
    $agentsDir = Split-Path -Parent $scriptDir
    $rulesStacksDir = Join-Path $agentsDir "rules\stacks"

    $steps = @()
    foreach ($stack in $touchedStacks) {
        if (-not $stack -or ($injected -contains $stack)) { continue }
        $ruleFile = Join-Path $rulesStacksDir "$stack.md"
        if (Test-Path $ruleFile) {
            $ruleBody = Get-Content -Path $ruleFile -Raw -Encoding UTF8
            $steps += @{
                systemMessage = @{
                    systemMessage = "[AGYToolkit Scoped Rule Activated: $stack]`n$ruleBody"
                }
            }
            $injected += $stack
        }
    }

    if ($steps.Count -gt 0) {
        Set-Content -Path $stateFile -Value (ConvertTo-Json -InputObject @($injected) -Compress) -Encoding UTF8
    }

    $out = @{
        injectSteps         = @($steps)
        terminationBehavior = ""
    }
    Write-Output ($out | ConvertTo-Json -Depth 6 -Compress)
}
catch {
    Write-Output '{"injectSteps":[],"terminationBehavior":""}'
}
