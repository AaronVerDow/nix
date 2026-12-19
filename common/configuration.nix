# This is your system's configuration file.
# Use this to configure your system environment (it replaces /etc/nixos/configuration.nix)
{
  inputs,
  outputs,
  lib,
  config,
  pkgs,
  ...
}:
{
  # You can import other NixOS modules here
  imports = [
    inputs.home-manager.nixosModules.home-manager
    ./via.nix
    # ./apparmor/apparmor_d_module.nix
  ];

  # Trust the internal CA that signs the .verdow.lan services on titanic.
  security.pki.certificateFiles = [ ./verdow-root.crt ];

  i18n.defaultLocale = "en_US.UTF-8";

  # used by redshift
  location = {
    # provider = "geoclue2";
    provider = "manual";
    latitude = 41.8832;
    longitude = -87.6324;
  };

  boot.loader.limine = {
    enable = true;
    efiSupport = true;
    extraEntries = ''
      /memtest86
        protocol: efi
        path: boot():///limine/efi/memtest86/memtest86.efi
    '';
    # 25.11 upgrade
    # extraConfig = ''
    # interface_help_hidden: yes
    # interface_branding:
    # term_font_scale: 2x2
    # '';
    enableEditor = true;
    additionalFiles = {
      "efi/memtest86/memtest86.efi" = "${pkgs.memtest86-efi}/BOOTX64.efi";
    };
    style = {
      interface = {
        # branding = null; # broken
        # helpHidden = true; # broken
      };
      wallpapers = [
        ./boot.jpg
      ];
    };

  };

  # required for apropos and qman, but makes builds longer
  # documentation.man.generateCaches = true;

  nixpkgs = {
    overlays = [
      outputs.overlays.additions
      outputs.overlays.modifications
      outputs.overlays.unstable-packages

      # (final: prev: {
      # apparmor-d = final.callPackage ./apparmor/apparmor-d_package.nix { };
      # })
    ];
    config = {
      allowUnfree = true;
      permittedInsecurePackages = [
        "python3.12-ecdsa-0.19.1"
        "qtwebengine-5.15.19"
      ];
    };
  };

  nix =
    let
      flakeInputs = lib.filterAttrs (_: lib.isType "flake") inputs;
    in
    {
      settings = {
        # Enable flakes and new 'nix' command
        experimental-features = "nix-command flakes";
        # Opinionated: disable global registry
        flake-registry = "";
        # Workaround for https://github.com/NixOS/nix/issues/9574
        nix-path = config.nix.nixPath;
        auto-optimise-store = true;
        trusted-users = [
          "root"
          "averdow"
        ];
      };
      channel.enable = false;

      registry = lib.mapAttrs (_: flake: { inherit flake; }) flakeInputs;
      nixPath = lib.mapAttrsToList (n: _: "${n}=flake:${n}") flakeInputs;
    };

  security.sudo.extraRules = [
    {
      users = [ "averdow" ];
      commands = [
        {
          # command = "${pkgs.util-linux}/bin/dmesg";
          command = "/run/current-system/sw/bin/dmesg";
          options = [ "NOPASSWD" ];
        }
        {
          command = "${pkgs.liboping}/bin/noping";
          options = [ "NOPASSWD" ];
        }
      ];
    }
  ];

  users.users = {
    averdow = {
      initialPassword = "correcthorsebatterystaple";
      isNormalUser = true;
      # Public SSH keys trusted on every host. Public keys are safe to commit.
      # To add a TPM-backed key (agent enabled via services.ssh-tpm-agent in
      # common/home.nix):
      #   ssh-tpm-keygen                        # writes ~/.ssh/id_ecdsa.tpm + .pub
      #   cat ~/.ssh/id_ecdsa.pub               # paste the output into the list
      # The private key stays sealed in this machine's TPM and cannot be copied.
      openssh.authorizedKeys.keys = [
	"ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBINIOeQHOawICuTv7ZdES5fnULIBrVABXee/R9K9LN8IbbfLdmS3UYvURBFXmYQ54BdZcZRuWdH7Uf2NoQSh3GI= averdow@titanic"
	"ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBHUCrdIW8u20HA9DUpMBlnNgkTlXOiKf2kIX4GHW1bllm1Nyx0zzl4vGPoin4/B5dqLbjph9bUONMau/BuZ5S8M= averdow@ipad"
      ];
      extraGroups = [
        "networkmanager"
        "wheel"
        "adm"
        "input"
        "audio"
        "docker"
        "dialout"
        "zfs"
        "disk"
        "libvirtd"
        "tss"
      ];
      packages = with pkgs; [
        neovim
        btop
        git
        ranger
        tldr
        lolcat
        direnv
        fd
        killall
        unzip
        onefetch
        which
        jq
      ];
    };
  };

  environment.systemPackages = with pkgs; [
    nix-output-monitor # nom upgrades nix with prettier output
    nvd # diff derevations
    nh # uses packages above for os builds
    liboping
    gdu
    restic
    screen
    kitty
    apparmor-parser

    # jenkins temp fix
    git
    nix
  ];

  networking.networkmanager = {
    enable = true;
    wifi.powersave = false; # helps with barrier and mouse jumps?
  };

  # allow access for barrier
  networking.firewall.allowedTCPPorts = [ 24800 ];

  time.timeZone = "America/Chicago";

  # Allow the user to use the TPM for ssh-tpm-agent (see common/home.nix).
  security.tpm2.enable = true;

  services.openssh = {
    enable = true;
    settings = {
      X11Forwarding = true;
      PermitRootLogin = "no";
    };
  };

  # 25.11 upgrade
  # services.logind.extraConfig = ''
  # don't shutdown when power button is short-pressed
  # HandlePowerKey="ignore";
  # '';

  environment.sessionVariables = {
    MOZ_USE_XINPUT2 = "1"; # touchscreen support for firefox
    NH_FLAKE = "/home/averdow/git/nix"; # used by nix helper
    MANPAGER = "nvim +Man!";
    NIX_SHELL_PRESERVE_PROMPT = 1;
    NIXPKGS_ALLOW_UNFREE = 1;
    EDITOR = "nvim";
    OPENAI_API_BASE = "http://titanic-tail:11433/v1";
    OPENAI_API_KEY = "{{ secrets.openai_key }}";
    ANTHROPIC_BASE_URL = "http://titanic-tail:11433";
    ANTHROPIC_AUTH_TOKEN = "{{ secrets.anthropic_token }}";
    ANTHROPIC_API_KEY = "";
  };

  # Keychron isn't currenlty included by via
  services.udev.extraRules = ''

    # K9 Pro
    KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3434", ATTRS{idProduct}=="0290", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # K7 Pro
    KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3434", ATTRS{idProduct}=="0270", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # Q0
    KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3434", ATTRS{idProduct}=="0800", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # K11 Max
    KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3434", ATTRS{idProduct}=="0ab3", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # K2
    KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="05ac", ATTRS{idProduct}=="024f", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # Kanata
    KERNEL=="uinput", MODE="0660", GROUP="uinput", OPTIONS+="static_node=uinput"

    # Arduino Nano ESP32 (NORA), including DFU bootloader
    SUBSYSTEM=="usb", ATTR{idVendor}=="2341", ATTR{idProduct}=="0070", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"

    # Espressif USB JTAG/serial and DFU bootloader
    SUBSYSTEM=="usb", ATTR{idVendor}=="303a", ATTR{idProduct}=="1001", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"
    SUBSYSTEM=="usb", ATTR{idVendor}=="303a", ATTR{idProduct}=="4001", MODE="0660", GROUP="users", TAG+="uaccess", TAG+="udev-acl"
  '';

  systemd.services.update-tldr = {
    description = "Update tldr database";
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.tldr}/bin/tldr --update";
      User = "averdow";
    };
  };

  systemd.timers.update-tldr = {
    description = "Weekly timer for updating tldr database";
    timerConfig = {
      OnCalendar = "weekly";
      Persistent = true;
    };
    wantedBy = [ "timers.target" ];
  };

  # Kanata requirements
  boot.kernelModules = [ "uinput" ];
  hardware.uinput.enable = true;
  users.groups.uinput = { };
  systemd.services.kanata-internalKeyboard.serviceConfig = {
    SupplementaryGroups = [
      "input"
      "uinput"
    ];
  };

  zramSwap = {
    enable = true;
    algorithm = "lz4"; # lz4 or zstd. Currently on lz4 for higher speeds during compile
    memoryPercent = 100; # available uncompressed space, relative to RAM
  };

  # Reduce swappiness to avoid excessive swapping
  boot.kernel.sysctl = {
    "vm.swappiness" = 20; # Default 60, lower for less swapping
  };

  # this will trigger additional configuration in ./apparmor.nix
  security.apparmor.enable = false;

  # add a boot entry with apparmor enabled
  # specialisation = {
  # with-apparmor = {
  # configuration = {
  # security.apparmor.enable = lib.mkForce true;
  # };
  # };
  # };

  services.dbus.apparmor = "enabled";
  security.auditd.enable = true;

  # security.apparmor.enable = lib.mkDefault true;
  # security.apparmor.enableCache = true;
  # security.apparmor.killUnconfinedConfinables = false;

  security.audit.backlogLimit = 8192;

  # security.apparmor_d = {
  # enable = true;
  # profiles = {
  # discord = "enforce";
  # # can't download files in enforce mode
  # "firefox.apparmor.d" = "complain";
  # ollama = "enforce";
  # };
  # };

  # https://nixos.wiki/wiki/FAQ/When_do_I_update_stateVersion
  system.stateVersion = "23.05";
}
