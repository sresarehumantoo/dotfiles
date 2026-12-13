function .. { Set-Location .. }
function ... { Set-Location ../.. }
# eza prints text, not objects: pipe Get-ChildItem (ls, dir, gci) instead.
if (Get-Command eza -CommandType Application -ErrorAction Ignore) {
    function ll { eza -la --icons=auto @args }
    function la { eza -a --icons=auto @args }
} else {
    function ll { Get-ChildItem -Force @args }
    function la { Get-ChildItem -Force -Name @args }
}
function q { exit }

if (Get-Command nvim -CommandType Application -ErrorAction Ignore) {
    $env:EDITOR = $env:VISUAL = 'nvim'
    Set-Alias vim nvim
}

# oh-my-zsh's git plugin names. gc, gcb, gl and gp are built-in aliases
# (Get-Content, Get-Clipboard, Get-Location, Get-ItemProperty), which outrank
# functions, so they go. gcm (Get-Command) stays.
Remove-Item Alias:gc, Alias:gcb, Alias:gl, Alias:gp -Force -ErrorAction Ignore

function g { git @args }
function ga { git add @args }
function gaa { git add --all @args }
function gb { git branch @args }
function gba { git branch --all @args }
function gc { git commit --verbose @args }
function gca { git commit --verbose --all @args }
function gcb { git checkout -b @args }
function gcmsg { git commit --message @args }
function gco { git checkout @args }
function gd { git diff @args }
function gds { git diff --staged @args }
function gf { git fetch @args }
function gl { git pull @args }
function glo { git log --oneline --decorate @args }
function glog { git log --oneline --decorate --graph @args }
function gp { git push @args }
function grb { git rebase @args }
function gst { git status @args }
function gsta { git stash push @args }
function gstp { git stash pop @args }
function gsw { git switch @args }
function gswc { git switch --create @args }
