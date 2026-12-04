$path = Join-Path $PSScriptRoot '../output/podcast_script-bobai_gold_robbery-mystery-20261203.md'
$enc = [System.Text.Encoding]::UTF8
$lines = [System.IO.File]::ReadAllLines($path, $enc)

# body range: after the first '---' line, before the last '---' line
$start = -1
$lastDash = -1
for ($i = 0; $i -lt $lines.Count; $i++) {
  $t = $lines[$i].Trim()
  if ($t -eq '---') {
    if ($start -eq -1) { $start = $i + 1 }
    $lastDash = $i
  }
}
$body = $lines[$start..($lastDash - 1)]

function StripLen([string]$t) {
  $s = [regex]::Replace($t, '\u3010[^\u3011]*\u3011', '')
  $s = [regex]::Replace($s, '\[IMAGE@[^\]]*\]', '')
  $s = [regex]::Replace($s, '\s', '')
  return $s.Length
}

$bodyChars = StripLen ($body -join "`n")
Write-Output ("BODY_CHARS=" + $bodyChars)

$allChars = StripLen ([System.IO.File]::ReadAllText($path, $enc))
Write-Output ("ALL_CHARS=" + $allChars)

# anchor timestamps at ~250 chars per minute
$cum = 0
foreach ($ln in $body) {
  if ($ln -match '\[IMAGE@(T\d+)\]') {
    $tag = $Matches[1]
    $sec = [math]::Round($cum * 60 / 250)
    $mm = [int][math]::Floor($sec / 60)
    $ss = [int]($sec % 60)
    $stamp = ('{0:d2}:{1:d2}' -f $mm, $ss)
    Write-Output ("TS T" + $tag + " " + $stamp + " (cum=" + $cum + ")")
  }
  $cum += StripLen $ln
}
Write-Output ("TOTAL_CUM=" + $cum)
