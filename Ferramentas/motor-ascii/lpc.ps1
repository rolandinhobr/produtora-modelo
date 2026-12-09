$env:MOTOR_RAIZ = "C:\Users\<USUARIO>\Arquivos\PRODUTORA ROLANDINHO"
$M = "C:\Users\<USUARIO>\Arquivos\PRODUTORA ROLANDINHO\Ferramentas\motor-ascii\motor.mjs"
$P = "\\<IP-DO-NAS>\NAS ROLANDINHO\PONTE\motor-ascii\p3"
node $M mundo "$P\lapis.json" --altura 2160 --quadro 120 --png "$P\lapis_4k.png" 2>&1 | Select-String "rror|quadro" | Select-Object -Last 2
