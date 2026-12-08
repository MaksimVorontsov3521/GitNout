param([string[]]$Files)
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$out = @()
try {
  foreach ($f in $Files) {
    $doc = $word.Documents.Open($f, $false, $false)
    try {
      if ($doc.TablesOfContents.Count -gt 0) { $doc.TablesOfContents.Item(1).Update() | Out-Null }
      $doc.Fields.Update() | Out-Null
      $doc.Repaginate()
      $pages = $doc.ComputeStatistics(2)
      $heads = @()
      for ($i = 1; $i -le $doc.Paragraphs.Count; $i++) {
        $p = $doc.Paragraphs.Item($i)
        if ($p.OutlineLevel -eq 1) {
          $pg = $p.Range.Information(3)
          $txt = $p.Range.Text.Trim()
          if ($txt.Length -gt 80) { $txt = $txt.Substring(0,80) }
          $heads += [pscustomobject]@{ page = $pg; text = $txt }
        }
      }
      $doc.Save()
      $out += [pscustomobject]@{ file = [System.IO.Path]::GetFileName($f); pages = $pages; headings = $heads }
    } finally {
      $doc.Close(0)
    }
  }
} finally {
  $word.Quit()
}
$out | ConvertTo-Json -Depth 4 | Out-File -FilePath (Join-Path (Split-Path $Files[0]) 'finalize_log.json') -Encoding utf8
foreach ($o in $out) {
  Write-Output ('=== ' + $o.file + ' | pages ' + $o.pages)
  foreach ($h in $o.headings) { Write-Output ('  p.' + $h.page + '  ' + $h.text) }
}