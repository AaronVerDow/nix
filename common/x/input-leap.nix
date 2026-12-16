{pkgs, ...}: let
  # Launch the InputLeap GUI on login.  The connection/server layout is managed
  # manually through the GUI, so only flip the flags that make the GUI start the
  # backend automatically and hide to the tray, leaving the rest of the config
  # untouched.
  inputLeapAutostart = pkgs.writeShellScriptBin "input-leap-autostart" ''
    set -euo pipefail

    conf="$HOME/.config/InputLeap/InputLeap.conf"

    if [ -f "$conf" ]; then
      set_ini() {
        if ${pkgs.gnugrep}/bin/grep -q "^$1=" "$conf"; then
          ${pkgs.gnused}/bin/sed -i "s|^$1=.*|$1=$2|" "$conf"
        else
          ${pkgs.gnused}/bin/sed -i "/^\[General\]/a $1=$2" "$conf"
        fi
      }

      set_ini autoStart true
      set_ini autoHide true
      set_ini startedBefore true
    fi

    exec ${pkgs.input-leap}/bin/input-leap
  '';
in {
  home.packages = [
    pkgs.input-leap
    inputLeapAutostart
  ];
}
