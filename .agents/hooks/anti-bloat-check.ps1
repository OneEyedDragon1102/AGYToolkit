# Anti-Bloat Sentinel: Blocks AI emojis in code and monolithic file dumps (supports write_file and edit_file Edits[])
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

        $ext = [System.IO.Path]::GetExtension($path).ToLower()
        $codeExtensions = @(".java", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".py", ".go", ".rs", ".cpp", ".c", ".cs", ".json", ".yml", ".yaml", ".sql", ".sh", ".ps1", ".toml", ".properties")

        if ($codeExtensions -contains $ext) {
            $chunksToCheck = @()
            if ($toolName -eq "write_file" -and $args.Content) {
                $chunksToCheck += [string]$args.Content
            }
            elseif ($toolName -eq "edit_file") {
                if ($args.Replacement) {
                    $chunksToCheck += [string]$args.Replacement
                }
                if ($args.Edits) {
                    foreach ($ed in $args.Edits) {
                        if ($ed.Replacement) {
                            $chunksToCheck += [string]$ed.Replacement
                        }
                    }
                }
            }

            # 1. Emoji detection (PowerShell 5.1 compatible surrogate-pair & symbol regex)
            $emojiPattern = "[\uD83C-\uDBFF\uDC00-\uDFFF\u2600-\u26FF\u2700-\u27BF]"
            foreach ($chunk in $chunksToCheck) {
                if ($chunk -match $emojiPattern) {
                    $response = @{
                        decision = "deny"
                        reason   = "Anti-Bloat Sentinel: Emojis detected in production code ($path). Remove all emojis before proceeding."
                    }
                    Write-Output ($response | ConvertTo-Json -Compress)
                    exit 0
                }
            }

            # 2. Monolithic file size gate (>600 lines)
            if ($toolName -eq "write_file" -and $args.Content -and -not $args.Append) {
                $lineCount = ($args.Content -split "\r?\n").Count
                if ($lineCount -gt 600) {
                    $response = @{
                        decision = "deny"
                        reason   = "Anti-Bloat Sentinel: Monolithic file detected ($lineCount lines in $path). Break down into modular components (max 600 lines per file)."
                    }
                    Write-Output ($response | ConvertTo-Json -Compress)
                    exit 0
                }
            }
            elseif ($toolName -eq "edit_file") {
                $resolvedPath = $path
                if (-not [System.IO.Path]::IsPathRooted($path) -and $payload.cwd) {
                    $resolvedPath = Join-Path $payload.cwd $path
                }
                if (Test-Path $resolvedPath) {
                    $existingLines = @(Get-Content -Path $resolvedPath -Encoding UTF8 -ErrorAction SilentlyContinue).Count
                    $deltaLines = 0
                    if ($args.Target -ne $null -and $args.Replacement -ne $null) {
                        $tCount = ([string]$args.Target -split "\r?\n").Count
                        $rCount = ([string]$args.Replacement -split "\r?\n").Count
                        $deltaLines += ($rCount - $tCount)
                    }
                    if ($args.Edits) {
                        foreach ($ed in $args.Edits) {
                            $tCount = if ($ed.Target -ne $null) { ([string]$ed.Target -split "\r?\n").Count } else { 0 }
                            $rCount = if ($ed.Replacement -ne $null) { ([string]$ed.Replacement -split "\r?\n").Count } else { 0 }
                            $deltaLines += ($rCount - $tCount)
                        }
                    }
                    $projected = $existingLines + $deltaLines
                    if ($projected -gt 600) {
                        $response = @{
                            decision = "deny"
                            reason   = "Anti-Bloat Sentinel: Edit pushes $path to $projected lines (max 600 lines per file). Modularize before expanding."
                        }
                        Write-Output ($response | ConvertTo-Json -Compress)
                        exit 0
                    }
                }
            }
        }
    }

    Write-Output '{"decision": "allow"}'
}
catch {
    Write-Output '{"decision": "allow"}'
}
