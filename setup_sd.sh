#!/bin/bash
# Writes first-boot settings (user, Wi-Fi, hostname, SSH, time zone) onto a
# freshly flashed Raspberry Pi OS SD card, for when Imager's customisation
# didn't stick. Run on the Mac with the SD card inserted:
#     bash setup_sd.sh
# Passwords are typed at prompts and never echoed. The Pi password sits on the
# card only until first boot, when the Pi deletes it; the Wi-Fi password stays
# in network-config (the Pi keeps a copy of it anyway).
set -euo pipefail

BOOT=/Volumes/bootfs
HOSTNAME=trainpi
USERNAME=pi
TIMEZONE=America/New_York
COUNTRY=US

[ -f "$BOOT/cmdline.txt" ] || { echo "SD card not found at $BOOT. Insert it and try again."; exit 1; }

read -r -p "Wi-Fi network name: " SSID
[ -n "$SSID" ] || { echo "Wi-Fi network name is required."; exit 1; }
read -r -s -p "Wi-Fi password for \"$SSID\": " WIFIPASS; echo
read -r -s -p "New password for Pi user '$USERNAME': " PIPASS; echo
read -r -s -p "Type it again: " PIPASS2; echo
[ "$PIPASS" = "$PIPASS2" ] || { echo "Pi passwords didn't match."; exit 1; }

# Back up the originals once.
mkdir -p "$BOOT/originals"
for f in user-data network-config meta-data cmdline.txt; do
  [ -f "$BOOT/originals/$f" ] || cp "$BOOT/$f" "$BOOT/originals/$f"
done

SSID="$SSID" WIFIPASS="$WIFIPASS" PIPASS="$PIPASS" BOOT="$BOOT" \
HOSTNAME="$HOSTNAME" USERNAME="$USERNAME" TIMEZONE="$TIMEZONE" COUNTRY="$COUNTRY" \
python3 - <<'PY'
import json, os, re, time
e = os.environ
q = json.dumps  # JSON strings are valid YAML double-quoted strings
boot = e["BOOT"]

user_data = f"""#cloud-config
hostname: {e['HOSTNAME']}
manage_etc_hosts: true
timezone: {e['TIMEZONE']}
keyboard:
  model: pc105
  layout: us
users:
- name: {e['USERNAME']}
  groups: users,adm,dialout,audio,netdev,video,plugdev,cdrom,games,input,gpio,spi,i2c,render,sudo
  shell: /bin/bash
  lock_passwd: false
  plain_text_passwd: {q(e['PIPASS'])}
ssh_pwauth: true
enable_ssh: true
bootcmd:
# Runs every boot: proves cloud-init is alive and shows which instance it thinks this is.
- [sh, -c, "{{ date; echo instance:; cat /run/cloud-init/.instance-id /var/lib/cloud/data/instance-id; }} > /boot/firmware/cloudinit-ran.txt 2>&1"]
runcmd:
- [systemctl, enable, --now, ssh]
# Leave a status report on the card we can read from the Mac.
- [sh, -c, "{{ date; hostname; id {e['USERNAME']}; hostname -I; nmcli -t dev status; nmcli -t -f SSID,CHAN,SIGNAL dev wifi; cloud-init status --long; }} > /boot/firmware/trainpi-status.txt 2>&1"]
# Scrub the plain-text Pi password off the card once the account exists.
- [sed, -i, '/plain_text_passwd/d', /boot/firmware/user-data]
"""

network_config = f"""network:
  version: 2
  wifis:
    renderer: NetworkManager
    wlan0:
      dhcp4: true
      optional: true
      regulatory-domain: {e['COUNTRY']}
      access-points:
        {q(e['SSID'])}:
          password: {q(e['WIFIPASS'])}
"""

# New instance id makes cloud-init run again even if the Pi already booted once.
iid = f"{e['HOSTNAME']}-{int(time.time())}"
meta_data = f"dsmode: local\ninstance-id: {iid}\ninstance_id: {iid}\n"

for name, text in [("user-data", user_data), ("network-config", network_config), ("meta-data", meta_data)]:
    with open(os.path.join(boot, name), "w") as f:
        f.write(text)

p = os.path.join(boot, "cmdline.txt")
cmd = open(p).read().strip()
cmd = re.sub(r"cfg80211\.ieee80211_regdom=\S+", f"cfg80211.ieee80211_regdom={e['COUNTRY']}", cmd)
if "ieee80211_regdom" not in cmd:
    cmd += f" cfg80211.ieee80211_regdom={e['COUNTRY']}"
open(p, "w").write(cmd + "\n")
PY

touch "$BOOT/ssh"   # older-style SSH switch, harmless belt-and-braces
sync
echo
echo "Done. Settings written for user '$USERNAME' on Wi-Fi \"$SSID\"."
echo "Eject the card (diskutil eject $BOOT), put it in the Pi, power on, wait ~5 minutes,"
echo "then: ssh $USERNAME@$HOSTNAME.local"
