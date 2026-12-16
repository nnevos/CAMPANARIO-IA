# Ponte do Campanario (M17) com o Windows: um processo do PowerShell 5.1 que recebe um comando JSON por linha no stdin
# e responde uma linha JSON no stdout. Usa so o que vem com o Windows: WinRT (sessoes de midia), Core Audio (volume e
# dispositivos, por audio.cs) e UI Automation do .NET (elementos de janelas). Nada e instalado.
$ErrorActionPreference = "Stop"
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -Path (Join-Path $PSScriptRoot "audio.cs")
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
Function Await($t, $rt) { $a = $asTaskGeneric.MakeGenericMethod($rt); $n = $a.Invoke($null, @($t)); [void]$n.Wait(8000); $n.Result }
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime] | Out-Null
$TSM = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$A = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]

Function Sessoes {
  $m = Await ($TSM::RequestAsync()) ($TSM)
  $atual = $m.GetCurrentSession()
  $out = @()
  foreach ($s in $m.GetSessions()) {
    $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $tl = $s.GetTimelineProperties(); $pb = $s.GetPlaybackInfo()
    $out += [ordered]@{ app = $s.SourceAppUserModelId; estado = "$($pb.PlaybackStatus)"; titulo = "$($p.Title)";
      artista = "$($p.Artist)"; album = "$($p.AlbumTitle)"; posicao = [math]::Round($tl.Position.TotalSeconds, 1);
      duracao = [math]::Round($tl.EndTime.TotalSeconds, 1); atual = ($atual -ne $null -and $atual.SourceAppUserModelId -eq $s.SourceAppUserModelId);
      pode = [ordered]@{ pausar = $pb.Controls.IsPauseEnabled; tocar = $pb.Controls.IsPlayEnabled; proxima = $pb.Controls.IsNextEnabled;
        anterior = $pb.Controls.IsPreviousEnabled; posicao = $pb.Controls.IsPlaybackPositionEnabled } }
  }
  return ,$out
}

Function Controlar($app, $acao, $segundos) {
  $m = Await ($TSM::RequestAsync()) ($TSM)
  $s = $m.GetSessions() | ? { $_.SourceAppUserModelId -eq $app } | Select -First 1
  if (-not $s) { throw "sessao de midia nao encontrada: $app" }
  switch ($acao) {
    "pausar" { return Await ($s.TryPauseAsync()) ([bool]) }
    "continuar" { return Await ($s.TryPlayAsync()) ([bool]) }
    "alternar" { return Await ($s.TryTogglePlayPauseAsync()) ([bool]) }
    "proxima" { return Await ($s.TrySkipNextAsync()) ([bool]) }
    "anterior" { return Await ($s.TrySkipPreviousAsync()) ([bool]) }
    "posicao" { return Await ($s.TryChangePlaybackPositionAsync([long]([double]$segundos * 10000000))) ([bool]) }
    default { throw "acao desconhecida: $acao" }
  }
}

Function Raiz($hwnd) { return $A::FromHandle([IntPtr][long]$hwnd) }

Function Elementos($hwnd, $tipos, $busca, $max, $depois) {
  $root = Raiz $hwnd
  $all = $root.FindAll($TS::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $out = @(); $on = -not $depois; $i = 0
  foreach ($e in $all) {
    $c = $e.Current; $n = $c.Name
    if (-not $on) { if ($n -eq $depois) { $on = $true }; continue }
    $t = $c.ControlType.ProgrammaticName -replace "ControlType.", ""
    if (-not $n) { continue }
    if ($tipos -and ($tipos -notcontains $t)) { continue }
    if ($busca -and ($n -notlike "*$busca*")) { continue }
    $marcado = $null
    if ($t -eq "CheckBox" -or $t -eq "Button") {
      $tp = $null
      if ($e.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$tp)) { $marcado = "$($tp.Current.ToggleState)" }
    }
    $out += [ordered]@{ i = $i; tipo = $t; nome = $n; ativo = $c.IsEnabled; marcado = $marcado }
    $i++
    if ($out.Count -ge $max) { break }
  }
  return ,$out
}

Function Achar($hwnd, $nome, $tipo, $indice) {
  $root = Raiz $hwnd
  $all = $root.FindAll($TS::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $k = 0
  foreach ($e in $all) {
    $c = $e.Current
    if ($c.Name -ne $nome) { continue }
    if ($tipo -and (($c.ControlType.ProgrammaticName -replace "ControlType.", "") -ne $tipo)) { continue }
    if ($k -eq [int]$indice) { return $e }
    $k++
  }
  throw "elemento nao encontrado: $nome"
}

Function Acionar($hwnd, $nome, $tipo, $indice) {
  $e = Achar $hwnd $nome $tipo $indice
  $p = $null
  if ($e.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$p)) { $p.Invoke(); return "invoke" }
  if ($e.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$p)) { $p.Toggle(); return "toggle" }
  if ($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$p)) { $p.Select(); return "select" }
  if ($e.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern, [ref]$p)) { $p.Expand(); return "expand" }
  throw "o elemento nao aceita ser acionado: $nome"
}

Function Valor($hwnd, $nome, $tipo, $indice, $valor) {
  $e = Achar $hwnd $nome $tipo $indice
  $p = $null
  if (-not $e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$p)) { throw "o elemento nao aceita texto: $nome" }
  $p.SetValue([string]$valor)
  return $p.Current.Value
}

while ($true) {
  $line = [Console]::In.ReadLine()
  if ($line -eq $null) { break }
  $res = [ordered]@{ ok = $true }
  try {
    $q = $line | ConvertFrom-Json
    switch ($q.cmd) {
      "ping" { $res.r = "pong" }
      "sessoes" { $res.r = Sessoes }
      "controlar" { $res.r = Controlar $q.app $q.acao $q.segundos }
      "volume" { $res.r = [ordered]@{ nivel = [math]::Round([CampAudio.Audio]::GetVolume() * 100); mudo = [CampAudio.Audio]::GetMute() } }
      "definir_volume" { [CampAudio.Audio]::SetVolume([float]([double]$q.nivel / 100)); $res.r = [math]::Round([CampAudio.Audio]::GetVolume() * 100) }
      "mudo" { [CampAudio.Audio]::SetMute([bool]$q.mudo); $res.r = [CampAudio.Audio]::GetMute() }
      "dispositivos" { $res.r = @([CampAudio.Audio]::Devices() | % { $p = $_ -split "`t"; [ordered]@{ padrao = ($p[0] -eq "*"); id = $p[1]; nome = $p[2] } }) }
      "definir_dispositivo" { [CampAudio.Audio]::SetDefault([string]$q.id); $res.r = $true }
      "apps" { $res.r = @(Get-StartApps | % { [ordered]@{ nome = $_.Name; id = $_.AppID } }) }
      "elementos" { $res.r = Elementos $q.hwnd $q.tipos $q.busca ([int]$q.max) $q.depois }
      "acionar" { $res.r = Acionar $q.hwnd $q.nome $q.tipo $q.indice }
      "valor" { $res.r = Valor $q.hwnd $q.nome $q.tipo $q.indice $q.valor }
      default { throw "comando desconhecido: $($q.cmd)" }
    }
  } catch { $res.ok = $false; $res.erro = "$($_.Exception.Message)" }
  [Console]::Out.WriteLine(($res | ConvertTo-Json -Compress -Depth 6))
  [Console]::Out.Flush()
}
