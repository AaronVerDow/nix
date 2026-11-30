# This is your home-manager configuration file
# Use this to configure your home environment (it replaces ~/.config/nixpkgs/home.nix)
{
  inputs,
  outputs,
  lib,
  config,
  pkgs,
  ...
}:

let
  rofiConfig = builtins.fetchGit {
    url = "https://github.com/adi1090x/rofi.git";
    rev = "3a28753b0a8fb666f4bd0394ac4b0e785577afa2";
  };

  # Start from the packaged config so all defaults stay in sync, then override
  # the selection highlight to draw only an accent-coloured border.
  skippyConfig = pkgs.runCommand "skippy-xd.rc" { } ''
    cat ${pkgs.skippy-xd}/etc/xdg/skippy-xd.rc > $out
    cat >> $out <<'EOF'

# Border-only selection highlight
[highlight]
tint = #4A9EFF
tintOpacity = 200
tintWindow = false
tintBorder = 2
EOF
  '';
in
{
  imports = [
    ./dconf/onboard.nix
    ./firefox/firefox.nix
    inputs.spicetify-nix.homeManagerModules.default
  ];

  # allow fonts to be used from package list
  fonts.fontconfig.enable = true;

  programs.spicetify =
    let
      spicePkgs = inputs.spicetify-nix.legacyPackages.${pkgs.stdenv.hostPlatform.system};
    in
    {
      enable = true;
      # https://github.com/Gerg-L/spicetify-nix/blob/master/docs/themes.md
      # theme = spicePkgs.themes.lucid;
      enabledCustomApps = with spicePkgs.apps; [
        newReleases
      ];
    };

  home.packages = lib.mkMerge [
    (with pkgs; [
      # Development Tools
      satisfactory-file-parser # TypeScript parser for Satisfactory save/blueprint files

      # Creative & Design Applications
      openscad # Programmatic CAD modeling
      openscad-post-processor
      mermaid-cli

      # Office & Productivity
      # if this breaks after an upate, remove ~/.config/discord
      (discord.override {
        withOpenASAR = true;
        withVencord = true;
        vencord = vencord;
      })
      my_numworks # Calculator
      onlyoffice-desktopeditors # Office suite
      gimp
      evince
      pdfCropMargins

      # Terminal & System Utilities
      arandr # Screen layout configuration
      my_camset # Camera settings utility
      copyq # Clipboard manager
      kitty # Terminal emulator
      cool-retro-term
      mlterm # Alternative terminal
      wavemon # Wireless monitoring
      xclip # Clipboard manager
      xkill # X11 window killer
      xrotate # Custom rotation package

      # System Monitoring & Control
      acpi # Battery information
      networkmanagerapplet
      pwvucontrol # Audio control
      volumeicon # Volume control

      # Window Management & Desktop Environment
      flashfocus # Focus animations
      nitrogen # Wallpaper manager
      # picom-pijulius # Compositor
      picom
      rofi # Application launcher
      skippy-xd # Expose-style window overview (Mission Control)
      esshader

      # Input & Accessibility
      # 25.11
      input-leap
      onboard # On-screen keyboard
      touchegg # Touchscreen gestures
      unstable.restream
      restream-desktop # Desktop entry for restream preview

      # Screenshot & Screen Capture
      scrot # Screenshot utility
      xfce4-screenshooter

      # Fonts & Themes
      arc-icon-theme # Icon theme
      sweet-folders
      candy-icons
      # courier-prime
      # libertine
      # merriweather
      ubuntu-classic
      # iosevka
      # b612
      # victor-mono
      # google-fonts

      flatpak
      gamemode
      vlc

      (writeShellScriptBin "calculator_toggle" ''
        # Launch calculator or toggle visibility if running
        if ! ${pkgs.xdotool}/bin/xdotool search --name "Epsilon" > /dev/null; then
          ${pkgs.my_numworks}/bin/epsilon &
        fi
        WINDOW_ID=$(${pkgs.xdotool}/bin/xdotool search --name "Epsilon")
        if ${pkgs.xwininfo}/bin/xwininfo -id "$WINDOW_ID" | grep -q "Map State: IsViewable"; then
          ${pkgs.xdotool}/bin/xdotool windowminimize "$WINDOW_ID"
        else
          ${pkgs.xdotool}/bin/xdotool windowmap "$WINDOW_ID"
          ${pkgs.xdotool}/bin/xdotool windowactivate "$WINDOW_ID"
        fi
      '')

      (writeShellScriptBin "my_run" ''
        ${pkgs.rofi}/bin/rofi -show drun -theme ~/.config/rofi/launchers/type-1/style-5.rasi
      '')

      (writeShellScriptBin "my_touchrun" ''
        # need to add this to dotfiles still
        ${pkgs.rofi}/bin/rofi -show drun -theme ~/.config/rofi/touchscreen/touch.rasi
      '')

      (writeShellScriptBin "onboard_toggle" ''
        dbus-send --type=method_call --print-reply --dest=org.onboard.Onboard /org/onboard/Onboard/Keyboard org.onboard.Onboard.Keyboard.ToggleVisible
      '')

      (writeShellScriptBin "skippy_paging" ''
        range=$(${pkgs.awesome}/bin/awesome-client \
          'local s=(client.focus and client.focus.screen) or mouse.screen or screen.primary; local start=0; for i=1,s.index-1 do start=start+#screen[i].tags end; return start..","..#s.tags' \
          2>/dev/null | sed -n 's/.*string "\([0-9]*\),\([0-9]*\)".*/\1 \2/p')
        read -r start count <<< "$range"

        args=(--paging)
        if [ -n "''${start:-}" ]; then
          desks=""
          i=0
          while [ "$i" -lt "$count" ]; do
            d=$((start + i))
            if [ -n "$desks" ]; then desks="$desks,$d"; else desks="$d"; fi
            i=$((i + 1))
          done
          args+=(--desktop "$desks")
        fi

        if ! pgrep -x skippy-xd >/dev/null; then
          setsid ${pkgs.skippy-xd}/bin/skippy-xd --start-daemon \
            >/dev/null 2>&1 < /dev/null &
          sleep 0.5
        fi

        sel=$(${pkgs.skippy-xd}/bin/skippy-xd "''${args[@]}" \
          | grep -E '^-?[0-9]+$' | tail -n 1)

        in_range=0
        if [ -n "$sel" ] && [ "$sel" -ge 0 ]; then
          in_range=1
          if [ -n "''${start:-}" ] \
             && { [ "$sel" -lt "$start" ] || [ "$sel" -ge $((start + count)) ]; }; then
            in_range=0
          fi
        fi

        if [ "$in_range" = 1 ]; then
          ${pkgs.awesome}/bin/awesome-client "
            local d = $sel
            local i = 0
            for si = 1, screen.count() do
              for _, t in ipairs(screen[si].tags) do
                if i == d then
                  t:view_only()
                  mouse.screen = screen[si]
                  return
                end
                i = i + 1
              end
            end
          " >/dev/null
        fi
      '')

      # Static wallpapers (default)
      (writeShellScriptBin "wallpaper_set" ''
        ${pkgs.nitrogen}/bin/nitrogen ~/.config/wallpaper --set-zoom-fill --head=0
        ${pkgs.nitrogen}/bin/nitrogen ~/.config/wallpaper --set-zoom-fill --head=1 || true
        ${pkgs.nitrogen}/bin/nitrogen ~/.config/wallpaper --set-zoom-fill --head=2 || true
      '')

      (writeShellScriptBin "wallpaper_rotate" ''
        file="$1"
        [ -z "$file" ] && file=$( find ~/git/wallpapers/pics -type f | shuf -n 1 )
        echo "$file"
        ln -sf "$file" ~/.config/wallpaper
        wallpaper_set
      '')

      # Animated wallpapers
      (writeShellScriptBin "wallpaper_shader_set" ''
        killall esshader || true
        nohup esshader --fullscreen --source ~/.config/wallpaper.glsl &>/dev/null &
      '')

      (writeShellScriptBin "wallpaper_shader_multi_set" ''
        killall esshader || true
        xrandr --query | grep connected | while read -r line; do
          dims=$(echo "$line" | grep -oE '[0-9]+x[0-9]+')
          width=$(echo "$dims" | awk -F'x' '{print $1}')
          height=$(echo "$dims" | awk -F'x' '{print $2}')
          [ -n "$width" ] && nohup esshader --width "$width" --height "$height" --source ~/.config/wallpaper.glsl &>/dev/null &
        done
      '')

      (writeShellScriptBin "wallpaper_shader_rotate" ''
        file="$1"
        [ -z "$file" ] && file=$( find ~/git/nix/common/x/wallpapers -type f | shuf -n 1 )
        echo "$file"
        ln -sf "$file" ~/.config/wallpaper.glsl
        wallpaper_shader_set
      '')

      (writeShellScriptBin "wallpaper_neowall_set" ''
        command -v neowall >/dev/null 2>&1 || { echo "neowall is not installed" >&2; exit 1; }
        neowall
      '')

      # Experimental: ask a local model on titanic for short AwesomeWM
      # workspace names. Sends window titles by default. Run manually:
      #   workspace_rename --dry-run
      #   workspace_rename --screenshots --model qwen2.5-vl-7b
      (writeShellScriptBin "workspace_rename" ''
        export PATH="${
          lib.makeBinPath [
            pkgs.python3
            pkgs.awesome
            pkgs.imagemagick
          ]
        }:$PATH"
        exec ${pkgs.python3}/bin/python3 ${./scripts/workspace_rename.py} "$@"
      '')

      (nix-run-desktop.launcher {
        nativeBuildInputs = [ blender ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ inkscape ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ freecad ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ kicad ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ obs-studio ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ drawing ];
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ via ];
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ tor-browser ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ chromium ];
        copy_icons = false;
      })
      (nix-run-desktop.launcher {
        nativeBuildInputs = [ openshot-qt ];
        copy_icons = false;
      })
    ])
  ];

  dconf.settings = {
    "org/gnome/desktop/interface" = {
      color-scheme = "prefer-dark";
    };
  };

  home.pointerCursor = {
    package = pkgs.volantes-cursors;
    name = "volantes_cursors";
    gtk.enable = true;
    x11.enable = true;
  };

  gtk = {
    enable = true;
    gtk4.theme = config.gtk.theme;
    iconTheme = {
      name = "Sweet-Rainbow";
      # name = "candy-icons";
      package = pkgs.sweet-folders;
      # package = pkgs.candy-icons;
    };
    theme = {
      name = "Adwaita-dark";
      package = pkgs.gnome-themes-extra;
    };
    # firefox uses GTK3 and may have an extra border
    gtk3.extraCss = ''
      .window-frame {
          box-shadow: 0 0 0 0;
          margin: 0;
      }
      window decoration {
          margin: 0;
          padding: 0;
          border: none;
      }
    '';
  };

  home.file = {
    "bin/autohidewibox.py".source = ./scripts/autohidewibox.py;
    ".config/picom/picom.conf".source = ../dotfiles/dot_config/picom/picom.conf;
    ".config/awesome/rc.lua".source = ../dotfiles/dot_config/awesome/rc.lua;
    ".config/skippy-xd/skippy-xd.rc".source = skippyConfig;
    ".config/touchegg/touchegg.conf".source = ../dotfiles/dot_config/touchegg/touchegg.conf;
    ".config/rofi/config.rasi".source = ../dotfiles/dot_config/rofi/config.rasi;
    ".config/rofi/touchscreen".source = ../dotfiles/dot_config/rofi/touchscreen;
    ".config/kitty/kitty.conf".source = ../dotfiles/dot_config/kitty/kitty.conf;
    ".config/volumeicon/volumeicon".source = ../dotfiles/dot_config/volumeicon/volumeicon;
    ".config/neowall/config.vibe".source = ../dotfiles/dot_config/neowall/config.vibe;
    ".config/Vencord/themes/ClearVision-v7-Sapphire-Vencord.css".source =
      ../dotfiles/dot_config/Vencord/themes/ClearVision-v7-Sapphire-Vencord.css;
    ".local/share/onboard/layouts/full.onboard".source =
      ../dotfiles/dot_local/share/onboard/layouts/full.onboard;
    ".local/share/onboard/layouts/full.svg".source =
      ../dotfiles/dot_local/share/onboard/layouts/full.svg;
  };

  home.activation.copyRofiConfig = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    mkdir -p ~/.config/rofi
    chmod +w -R ~/.config/rofi # this allows the next copy to function
    ${pkgs.rsync}/bin/rsync -av --exclude 'config.rasi' ${rofiConfig}/files/ ~/.config/rofi/
    chmod +w ~/.config/rofi # this allows the config from dotfiles to be written
    mkdir -p ~/.local/share/fonts
    cp -f ${rofiConfig}/fonts/* ~/.local/share/fonts/
  '';

  # https://nixos.wiki/wiki/FAQ/When_do_I_update_stateVersion
  home.stateVersion = "23.05";
}
