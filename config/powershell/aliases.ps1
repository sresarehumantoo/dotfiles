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

# oh-my-zsh's git plugin names, minus gc, gcb, gl and gp: those are built-in
# aliases (Get-Content, Get-Clipboard, Get-Location, Get-ItemProperty), and a
# script run from this session would get git instead.
function g { git @args }
function ga { git add @args }
function gaa { git add --all @args }
function gb { git branch @args }
function gba { git branch --all @args }
function gca { git commit --verbose --all @args }
function gcmsg { git commit --message @args }
function gco { git checkout @args }
function gd { git diff @args }
function gds { git diff --staged @args }
function gf { git fetch @args }
function glo { git log --oneline --decorate @args }
function glog { git log --oneline --decorate --graph @args }
function grb { git rebase @args }
function gst { git status @args }
function gsta { git stash push @args }
function gstp { git stash pop @args }
function gsw { git switch @args }
function gswc { git switch --create @args }
