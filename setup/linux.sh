#!/bin/sh
# Junior AI Restaurant for Linux: installs it, repairs or updates it, and removes it.
#
#   curl -fsSL https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/install.sh | sh
#
# As root it becomes a system service with a user of its own that can't change the rest of the computer. As any other user
# everything stays in that user's home folder: on a desktop as an app in the menu, on a server as a service of that user.
# The page answers only on this computer until you let phones in. Chats, settings and sign-ins are never touched by an update.
#
# Options, after "sh -s --":
#   --language de   the language of the app; normally that of this terminal
#   --port 9000     another port than 8765
#   --service       run in the background on a desktop too
#   --uninstall     remove the program; asks what should happen to the chats. --purge deletes them without asking.
set -eu

ADDRESS=https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download
TITLE='Junior AI Restaurant' ID=junior-ai-restaurant COMMAND=junior-restaurant
ROOT=${DESTDIR:-}  # For tests and packages: everything is written below this folder.

say() { printf '%s\n' "$*"; }
fail() { printf 'Setup stopped: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# --- Python, the only thing that is needed ---------------------------------------------------------------------------------

find_python() {
  for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python3.10; do
    path=$(command -v "$name" 2>/dev/null) || continue
    if "$path" -c 'import sys, sqlite3, ssl, zipfile; sys.exit(sys.version_info < (3, 10) or sys.prefix != sys.base_prefix)' 2>/dev/null; then
      printf '%s' "$path"
      return
    fi
  done
  return 1
}

install_python() {
  say 'Installing Python 3...'
  if have apt-get; then apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3
  elif have dnf; then dnf install -y -q python3.13 || dnf install -y -q python3.12 || dnf install -y -q python3.11 || dnf install -y -q python3
  elif have zypper; then zypper -nq install python313 || zypper -nq install python312 || zypper -nq install python311
  elif have pacman; then pacman -S --noconfirm --needed python
  else return 1
  fi
}

# --- The files ---------------------------------------------------------------------------------------------------------------

download() {  # Puts the newest version into the folder $1, but only if it carries the signature of its publisher.
  "$python" -I - "$1" "$ADDRESS" <<'PYTHON'
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

KEY = int(
    "d424ada0c914e0f77394fb8371e5cea90c1d72e45212e9d594a554faed2b8d37c9b72d1c460f40e9de225186beaf9fd83519ed297212cf"
    "f9ff670d6626a1f22c15e211d1ed980d0c3887b5d9f40c20692f2c25035208010b7e52791743beb040ec743c5f7acb9c71225c33776463"
    "ae9341c8fb61154258f9f510ce8eb25cbc10856d911751e17ea8ecdc3954748c48b167555c57d08fb0b94f262deedf699e4c67ce5d7f19"
    "18f35d31a75a3644067b22bcabd08833317fdbf34594db8d8e230f533b73b2aa4fa32605c61202e04987bd1ab9b6dce910a23ec3d4fcbf"
    "36821c292de3aaa4e0ab12670d83ac3c50aa9504ddf492a29cc531d30e42ee33beba9aaf616d3f2c9603d71c8ab3d052a68188e67cd8ab"
    "4aff17fd09003086f415835fa8437a18727117baa83b6b809d7fa96db7f6eeed5f3bfce19c4efe3a1a8b65fd943434ccb1c6127ede044d"
    "b3467b48fd7e637bb8c21c8303674b51adb0167239e15e2f75f31e20eb807326d38b131dcd2c61f3ae9730df0e236c25e7d718fe2dbd", 16)
folder, address = Path(sys.argv[1]), sys.argv[2]


def get(name):
    with urllib.request.urlopen(f"{address}/{name}", timeout=60) as answer:
        return answer.read()


try:
    about, _, signature = get("surum.txt").strip().rpartition(b"\n")
    package = get("Junior-AI-Restaurant.zip")
except OSError as error:
    sys.exit(f"The download did not work: {error}")
end = bytes.fromhex("003031300d060960864801650304020105000420") + hashlib.sha256(about).digest()
if pow(int(signature or b"0", 16), 65537, KEY) != int.from_bytes(b"\1" + end.rjust((KEY.bit_length() + 7) // 8 - 2, b"\xff"), "big"):
    sys.exit("The download is not signed by its publisher.")
if hashlib.sha256(package).hexdigest() != json.loads(about)["ozet"]:
    sys.exit("The download is incomplete. Try again in a minute.")
with zipfile.ZipFile(io.BytesIO(package)) as content:
    for name in content.namelist():
        parts = name.split("/")[1:]
        if not parts or not parts[-1] or ".." in parts:
            continue
        folder.joinpath(*parts).parent.mkdir(parents=True, exist_ok=True)
        folder.joinpath(*parts).write_bytes(content.read(name))
PYTHON
}

place_files() {
  rm -rf "$app.new" "$app.old"
  mkdir -p "$app.new"
  here=$(cd "$(dirname "$0")/.." 2>/dev/null && pwd) || here=
  if [ "$(basename "$0")" = linux.sh ] && [ -f "$here/restaurant/version.json" ]; then  # From a downloaded folder.
    for part in restaurant setup restoran start.pyw LICENSE README.md README.tr.md; do
      if [ -e "$here/$part" ]; then cp -R "$here/$part" "$app.new/"; fi
    done
    find "$app.new" -name __pycache__ -type d -prune -exec rm -rf {} +
  else
    say 'Downloading...'
    download "$app.new" || exit 1
  fi
  chmod -R u=rwX,go=rX "$app.new"
  if [ -d "$app" ]; then mv "$app" "$app.old"; fi
  mv "$app.new" "$app"
  if [ -e "$app.old/data" ]; then mv "$app.old/data" "$app/data"; fi  # Somebody started this copy by hand; that data is not ours to delete.
  rm -rf "$app.old"
}

# --- Installing ----------------------------------------------------------------------------------------------------------------

write_unit() {  # $1: more lines for the service
  mkdir -p "$(dirname "$unit")"
  cat > "$unit" <<UNIT
[Unit]
Description=$TITLE
Documentation=https://github.com/demirfurkii/Junior-AI-Restaurant
StartLimitIntervalSec=300
StartLimitBurst=6

[Service]
Environment="JUNIOR_DATA=$data"
WorkingDirectory=$app
ExecStart=$python -X utf8 -m restaurant serve$port
Restart=on-failure
RestartSec=3
KillMode=mixed
TimeoutStopSec=30
$1
UNIT
}

write_command() {  # $1: how the program is started
  mkdir -p "$(dirname "$command")"
  cat > "$command" <<SCRIPT
#!/bin/sh
# Made by the setup of $TITLE. "$COMMAND --help" shows what it can do.
if [ "\${1:-}" = uninstall ]; then shift; exec sh '$setup' --uninstall "\$@"; fi
$1
SCRIPT
  chmod 755 "$command"
}

choose_language() {  # Of the terminal, unless one was given. Later it is changed in the settings.
  as_user env LC_ALL="${language:-${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}}" JUNIOR_DATA="$data" "$python" -B -c '
import sys
sys.path.insert(0, sys.argv[1])
from restaurant import i18n, paths, settings
if len(sys.argv) > 2 or not paths.SETTINGS.exists():
    settings.save(language=i18n.from_system())' "$app" ${language:+chosen}
}

install_system() {
  have systemctl && [ -d "$ROOT/run/systemd/system" ] || fail "this computer has no systemd. Run the same line as a normal user and start it with \"$COMMAND serve\"."
  if ! id "$account" >/dev/null 2>&1; then
    useradd --system --user-group --create-home --home-dir "$home" --shell "$(command -v bash || echo /bin/sh)" --comment "$TITLE" "$account"
  fi
  mkdir -p "$data" "$(dirname "$setup")"
  chown "$account:$account" "$home" "$data"
  chmod 750 "$home"
  place_files
  cp "$app/setup/linux.sh" "$setup"  # Belongs to root, unlike the program: nothing that the service can change is ever run as root.
  chown -R "$account:$account" "$app"
  choose_language
  write_unit "User=$account
Environment=\"HOME=$home\" SHELL=$(command -v bash || echo /bin/sh)
UMask=0077
NoNewPrivileges=yes
ProtectSystem=full
PrivateTmp=yes
RestrictSUIDSGID=yes

[Install]
WantedBy=multi-user.target"
  write_command "if [ \"\$(id -u)\" != 0 ]; then exec sudo \"\$0\" \"\$@\"; fi
ssh=\${SSH_CONNECTION:-\$({ tr '\\0' '\\n' < \"/proc/\$PPID/environ\"; } 2>/dev/null | sed -n 's/^SSH_CONNECTION=//p')}  # sudo leaves it out.
cd /
exec runuser -u $account -- env -i HOME='$home' PATH=\"\$PATH\" TERM=\"\${TERM:-dumb}\" LANG=\"\${LANG:-C.UTF-8}\" JUNIOR_DATA='$data' \\
  SSH_CONNECTION=\"\$ssh\" JUNIOR_SSH_USER=\"\${SUDO_USER:-root}\" '$python' -X utf8 '$app/start.pyw' \"\$@\""
  systemctl daemon-reload
  systemctl enable --quiet $ID.service
  systemctl restart $ID.service
}

install_for_user() {
  mkdir -p "$data"
  chmod 700 "$data"
  place_files
  choose_language
  write_unit '
[Install]
WantedBy=default.target'
  write_command "export JUNIOR_DATA='$data'
exec '$python' -X utf8 '$app/start.pyw' \"\$@\""
  if [ -n "$desktop" ]; then
    mkdir -p "$(dirname "$entry")"
    cat > "$entry" <<ENTRY
[Desktop Entry]
Type=Application
Name=$TITLE
Comment=Claude, GPT, Gemini, API models and free local models, working as one team
Exec="$command" open
Icon=$app/restaurant/web/icon.png
Terminal=false
Categories=Development;Utility;
ENTRY
  fi
  service=
  if have systemctl && systemctl --user daemon-reload 2>/dev/null; then
    if [ -z "$desktop" ] || systemctl --user --quiet is-enabled $ID.service 2>/dev/null; then
      systemctl --user enable --quiet $ID.service
      systemctl --user restart $ID.service
      service=yes
      if [ -z "$desktop" ] && ! loginctl enable-linger 2>/dev/null; then
        say "It ends when you sign out. To keep it running: sudo loginctl enable-linger $(id -un)"
      fi
    fi
  fi
}

wait_until_open() {
  tries=0
  until "$command" status >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ $tries -ge 40 ]; then
      "$command" status || true
      fail "the restaurant did not open. The reason is in: $COMMAND logs"
    fi
    sleep 1
  done
}

install() {
  python=$(find_python) || {
    [ "$system" ] || fail 'Python 3.10 or newer is needed. Install it first, for example with "sudo apt install python3".'
    install_python || true
    python=$(find_python) || fail 'Python 3.10 or newer is needed, and the packages of this system have none.'
  }
  if [ "$system" ]; then install_system; else install_for_user; fi
  number=$(sed -n 's/^{"number": \([0-9]*\).*/\1/p' "$app/restaurant/version.json")
  say "$TITLE $number is installed."
  if [ "$system" ] || [ "$service" ]; then
    wait_until_open
    say ''
    "$command" link
  elif [ -n "$desktop" ]; then
    say 'You find it in the menu of your desktop.'
    nohup "$command" open </dev/null >/dev/null 2>&1 &
  else
    say "Start it with: $COMMAND serve"
  fi
  case ":$PATH:" in *":$(dirname "$command"):"*) ;; *) say "Add $(dirname "$command") to your PATH to use the command \"$COMMAND\"." ;; esac
  say "All commands: $COMMAND --help"
}

# --- Removing --------------------------------------------------------------------------------------------------------------------

uninstall() {
  if [ "$system" ]; then
    systemctl disable --now --quiet $ID.service 2>/dev/null || true
  else
    systemctl --user disable --now --quiet $ID.service 2>/dev/null || true
    if "$command" status >/dev/null 2>&1; then fail 'the restaurant is open. Close its page, wait a few minutes and try again.'; fi
  fi
  rm -f "$unit" "$command" "$entry"
  rm -rf "$app"
  if [ "$system" ]; then
    rm -rf "$(dirname "$setup")"
    systemctl daemon-reload
  fi
  if [ -z "$purge" ] && [ -e "$data" ] && (: > /dev/tty) 2>/dev/null; then  # Only if there is somebody to ask.
    printf 'Delete everything in %s too: chats, settings, sign-ins and files? This cannot be undone. [y/N] ' "$keep" > /dev/tty
    read -r answer < /dev/tty || answer=
    case $answer in [yY]*) purge=yes ;; esac
  fi
  if [ "$purge" ]; then
    rm -rf "$keep"
    if [ "$system" ]; then userdel "$account" 2>/dev/null || true; fi
    say "$TITLE and everything in it has been removed."
  else
    for part in packages maps updates scratch; do rm -rf "${data:?}/$part"; done  # Can be fetched or made again.
    say "$TITLE has been removed. Your chats and settings are still in $keep."
  fi
}

# --- Start -------------------------------------------------------------------------------------------------------------------------

main() {
  language='' port='' purge='' action=install background=''
  while [ $# -gt 0 ]; do
    case $1 in
      --language) language=${2:?} && shift ;;
      --port) port=" --port $((${2:?}))" && shift ;;
      --service) background=yes ;;
      --uninstall) action=uninstall ;;
      --purge) purge=yes ;;
      *) fail "unknown option $1. Known are --language, --port, --service, --uninstall and --purge." ;;
    esac
    shift
  done
  [ "$(uname -s)" = Linux ] || [ "$ROOT" ] || fail 'this is not Linux. On Windows, download the zip file and open Install.cmd.'
  umask 022
  if [ "$(id -u)" = 0 ]; then
    system=yes desktop='' entry='' account=$COMMAND
    PATH=${ROOT:+$PATH:}/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin  # Not a Python in the home folder of root.
    app=$ROOT/opt/$ID home=$ROOT/var/lib/$ID command=$ROOT/usr/local/bin/$COMMAND setup=$ROOT/usr/local/lib/$ID/setup.sh
    unit=$ROOT/etc/systemd/system/$ID.service data=$home/data keep=$home  # The AI programs and their sign-ins are in there too.
    as_user() { runuser -u "$account" -- "$@"; }
  else
    base=${XDG_DATA_HOME:-$HOME/.local/share}
    system='' app=$base/$ID/app data=$base/$ID/data keep=$base/$ID command=$HOME/.local/bin/$COMMAND setup=$base/$ID/app/setup/linux.sh
    unit=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$ID.service entry=$base/applications/$ID.desktop desktop=''
    if [ -z "$background" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && [ -z "${SSH_CONNECTION:-}" ]; then desktop=yes; fi
    as_user() { "$@"; }
  fi
  $action
}

main "$@"  # Only now everything has arrived: a download that breaks off does nothing.
