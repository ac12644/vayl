# Records assets/quick-demo.gif from a real run of vayl-demo (offline, no API key).
# From the repo root, with vayl-demo on PATH:
#   vhs assets/demo/quick_demo.tape
Output assets/quick-demo.gif

Set Shell "bash"
Set FontSize 17
Set Width 1040
Set Height 700
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 60ms

Hide
Type "export PS1='$ ' && clear"
Enter
Show

Type "vayl-demo"
Sleep 500ms
Enter
Wait+Screen@30s /Next:/
Sleep 9s
