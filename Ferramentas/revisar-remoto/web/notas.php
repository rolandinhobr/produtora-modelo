<?php
// Notas da revisão remota sem login (rolandinho.com.br/revisao/api/notas.php).
// Cada revisão é um código (?r=...). Só existe se o publicar_web.py criou o marcador <dados>/<r>.ok.
// Cada navegador tem um id (pid) e um segredo; só quem tem o segredo reescreve as próprias notas.
// GET devolve todas as pessoas (sem os segredos). POST grava as notas e a decisão de uma pessoa.
header('Content-Type: application/json; charset=utf-8');
header('X-Robots-Tag: noindex, nofollow');
header('Cache-Control: no-store');
function sai($cod, $obj) { http_response_code($cod); echo json_encode($obj, JSON_UNESCAPED_UNICODE); exit; }
$dados = dirname($_SERVER['DOCUMENT_ROOT']) . '/revisao-dados';
$r = isset($_GET['r']) ? $_GET['r'] : '';
if (!preg_match('/^[a-z0-9-]{12,80}$/', $r)) sai(400, ['erro' => 'revisao']);
if (!file_exists("$dados/$r.ok")) sai(404, ['erro' => 'revisao']);
$fp = fopen("$dados/$r.json", 'c+');
if (!$fp) sai(500, ['erro' => 'gravar']);
flock($fp, LOCK_EX);
$txt = stream_get_contents($fp);
$db = $txt ? json_decode($txt, true) : [];
if (!is_array($db)) $db = [];
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
  $bruto = file_get_contents('php://input');
  if (strlen($bruto) > 300000) { flock($fp, LOCK_UN); sai(413, ['erro' => 'grande']); }
  $in = json_decode($bruto, true);
  $pid = isset($in['pid']) ? $in['pid'] : '';
  $seg = isset($in['segredo']) ? $in['segredo'] : '';
  if (!is_array($in) || !preg_match('/^[a-z0-9]{12,40}$/', $pid) || strlen($seg) < 20) { flock($fp, LOCK_UN); sai(400, ['erro' => 'pessoa']); }
  $h = hash('sha256', $seg);
  if (isset($db[$pid]) && !hash_equals($db[$pid]['h'], $h)) { flock($fp, LOCK_UN); sai(403, ['erro' => 'segredo']); }
  $com = (isset($in['comentarios']) && is_array($in['comentarios'])) ? array_slice($in['comentarios'], 0, 500) : [];
  $dec = (isset($in['decisoes']) && is_array($in['decisoes'])) ? $in['decisoes'] : [];
  $nome = isset($in['nome']) ? mb_substr(trim(strip_tags((string)$in['nome'])), 0, 60) : '';
  $db[$pid] = ['h' => $h, 'nome' => $nome, 'comentarios' => $com, 'decisoes' => (object)$dec, 'atualizado' => time()];
  ftruncate($fp, 0); rewind($fp);
  fwrite($fp, json_encode($db, JSON_UNESCAPED_UNICODE));
  fflush($fp);
}
flock($fp, LOCK_UN); fclose($fp);
$pub = [];
foreach ($db as $id => $p) { unset($p['h']); $pub[$id] = $p; }
echo json_encode(['pessoas' => (object)$pub], JSON_UNESCAPED_UNICODE);
