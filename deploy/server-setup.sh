#!/bin/sh
# First-boot setup for the site's Lightsail server (Ubuntu 24.04): SSH key,
# swap, automatic security updates, Docker and the Compose plugin.
#
# Pass it as the instance's launch script (user data). Lightsail wraps launch
# scripts in its own /bin/sh script and ignores this shebang, so keep it POSIX
# sh: no bash-only features such as `set -o pipefail`.
#
# Before using it, replace SSH_PUBLIC_KEY with the public key of the machine
# that will deploy (e.g. ~/.ssh/martinvolk-lightsail.pub on nitrogen).
set -eux
export DEBIAN_FRONTEND=noninteractive

SSH_PUBLIC_KEY="REPLACE-WITH-SSH-PUBLIC-KEY"

install -d -m 700 -o ubuntu -g ubuntu /home/ubuntu/.ssh
echo "$SSH_PUBLIC_KEY" >> /home/ubuntu/.ssh/authorized_keys
chown ubuntu:ubuntu /home/ubuntu/.ssh/authorized_keys
chmod 600 /home/ubuntu/.ssh/authorized_keys

# 2 GB swap, as headroom for building images on a 2 GB machine
if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Automatic security updates
apt-get update
apt-get install -y unattended-upgrades ca-certificates curl git
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF

# Docker Engine and the Compose plugin from Docker's apt repository
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
usermod -aG docker ubuntu

touch /var/local/first-boot-setup-done
