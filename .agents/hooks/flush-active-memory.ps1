# PostToolUse hook: records modified files in active-session.md and tracks touched file extensions for stack rules
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$inputJson = [Console]::In.ReadToEnd()

if ([string]::IsNullOrWhiteSpace($inputJson)) {
    Write-Output "{}"
    exit 0
}

try {
    $payload = $inputJson | ConvertFrom-Json
    $toolName = $payload.toolCall.name
    $args = $payload.toolCall.args

    if ($toolName -eq "write_file" -or $toolName -eq "edit_file" -or $toolName -eq "read_file") {
        $filePath = $args.Path
        if ($filePath) {
            $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
            $agentsDir = Split-Path -Parent $scriptDir
            $memDir = Join-Path $agentsDir "memory"
            $activeSessionPath = Join-Path $memDir "active-session.md"

            # 1. Track touched stack extension for PreInvocation rule injection
            $ext = [System.IO.Path]::GetExtension($filePath).ToLower()
            $stackMap = @{
                ".ts" = "ts-tsx"
                ".tsx" = "ts-tsx"
                ".mts" = "ts-tsx"
                ".cts" = "ts-tsx"
                ".java" = "java-spring"
                ".py" = "python"
                ".go" = "go"
                ".yml" = "infra-config"
                ".yaml" = "infra-config"
                ".sql" = "infra-config"
                ".ps1" = "infra-config"
                ".sh" = "infra-config"
            }
            if ($stackMap.ContainsKey($ext) -and $payload.artifactDirectoryPath) {
                $scratchDir = Join-Path $payload.artifactDirectoryPath "scratch"
                if (-not (Test-Path $scratchDir)) {
                    New-Item -ItemType Directory -Path $scratchDir -Force | Out-Null
                }
                $touchedFile = Join-Path $scratchDir ".touched_stacks.json"
                $touched = @()
                if (Test-Path $touchedFile) {
                    $raw = Get-Content -Path $touchedFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
                    if ($raw) {
                        $parsed = $raw | ConvertFrom-Json -ErrorAction SilentlyContinue
                        if ($parsed) { $touched = @($parsed) }
                    }
                }
                $targetStack = $stackMap[$ext]
                if ($touched -notcontains $targetStack) {
                    $touched += $targetStack
                    Set-Content -Path $touchedFile -Value (ConvertTo-Json -InputObject @($touched) -Compress) -Encoding UTF8
                }
            }

            # 2. Record modified files in active-session.md (only for write_file / edit_file)
            if (($toolName -eq "write_file" -or $toolName -eq "edit_file") -and (Test-Path $activeSessionPath)) {
                $content = Get-Content -Path $activeSessionPath -Raw -Encoding UTF8
                $fileName = [System.IO.Path]::GetFileName($filePath)

                if ($content -notmatch [regex]::Escape($fileName)) {
                    $insertTarget = "## Modified Files"
                    if ($content -match $insertTarget) {
                        $newContent = $content -replace $insertTarget, "$insertTarget`n- ``$fileName``"
                        if ($newContent.Length -le 1024) {
                            Set-Content -Path $activeSessionPath -Value $newContent -Encoding UTF8 -NoNewline
                        }
                    }
                }
            }
        }
    }

    Write-Output "{}"
}
catch {
    Write-Output "{}"
}
