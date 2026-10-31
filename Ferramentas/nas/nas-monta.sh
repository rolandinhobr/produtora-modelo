#!/bin/zsh
# Mantém o compartilhamento "NAS ROLANDINHO" montado em /Volumes/NAS ROLANDINHO (Mac).
# Roda pelo LaunchAgent br.rolandinho.nas-monta a cada 2 min. Fora de casa (NAS fora do alcance) não faz nada.
NAS=<IP-DO-NAS>; PONTO="/Volumes/NAS ROLANDINHO"
mount | grep -q " on $PONTO (" && exit 0
nc -z -G 2 $NAS 445 >/dev/null 2>&1 || exit 0
/usr/bin/osascript -e 'mount volume "smb://rolandinho@<IP-DO-NAS>/NAS%20ROLANDINHO"' >/dev/null 2>&1 \
  && echo "$(date '+%F %T') montado" || echo "$(date '+%F %T') falhou ao montar"
