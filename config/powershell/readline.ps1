Set-PSReadLineOption -EditMode Vi

# Steady block in command mode, blinking block in insert, as zle-keymap-select
# does in config/shell/zsh/keybinds.zsh. The prompt theme's cursor_style puts
# the blinking block back at every prompt, after anything that changed it.
Set-PSReadLineOption -ViModeIndicator Script -ViModeChangeHandler {
    if ($args[0] -eq 'Command') { [Console]::Write("`e[2 q") } else { [Console]::Write("`e[1 q") }
}

Set-PSReadLineKeyHandler -ViMode Insert -Chord Ctrl+a -Function BeginningOfLine
Set-PSReadLineKeyHandler -ViMode Insert -Chord Ctrl+e -Function EndOfLine
Set-PSReadLineKeyHandler -ViMode Command -Chord Ctrl+a -Function BeginningOfLine
Set-PSReadLineKeyHandler -ViMode Command -Chord Ctrl+e -Function EndOfLine

# 32767 is PSReadLine's ceiling; zsh's history here is unbounded.
Set-PSReadLineOption -MaximumHistoryCount 32767 -HistoryNoDuplicates
Set-PSReadLineOption -PredictionSource History -PredictionViewStyle InlineView
Set-PSReadLineOption -BellStyle None
