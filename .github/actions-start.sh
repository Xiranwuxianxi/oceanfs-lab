#!/bin/bash
# Start the official OceanSeek Compose deployment without its monitoring stack.
set -euo pipefail
sudo rm -rf /usr/local/lib/android /usr/share/dotnet /opt/ghc &
sudo fallocate -l 8G /mnt/oceanseek.swap && sudo chmod 600 /mnt/oceanseek.swap
sudo mkswap /mnt/oceanseek.swap >/dev/null && sudo swapon /mnt/oceanseek.swap
sudo sysctl -qw fs.aio-max-nr=1048576 vm.max_map_count=655360
(sudo apt-get install -qqy fuse3 >/dev/null 2>&1 || true; pip install -q pymysql) &
curl -fsSL "https://raw.githubusercontent.com/oceanbase/docker-images/1419dedb6fa4801775941511a5b6c17311d599d1/oceanseek/compose.yaml" -o compose.yaml
timeout 1000 docker compose up -d --quiet-pull observer-bootstrap 2>&1 | tail -3
timeout 600 docker compose wait observer-bootstrap
wait
OB_PW=$(docker compose exec -T observer cat /run/secrets/ob_root_password | tr -d '\r\n')
echo "::add-mask::$OB_PW"; echo "OB_PW=$OB_PW" >> "$GITHUB_ENV"
OB_PW=$OB_PW python3 sql.py tenant
