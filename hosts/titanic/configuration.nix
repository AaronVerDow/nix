{
  inputs,
  outputs,
  pkgs,
  lib,
  config,
  ...
}:

{
  disabledModules = [ "services/networking/x2goserver.nix" ];
  imports = [
    ./hardware-configuration.nix
    ../../common/configuration.nix
    # ../../common/x/configuration.nix
    ./selfhosted/selfhosted.nix
    ./internal-ca.nix
    ./sso.nix
    ./x2goserver.nix
  ];

  services.displayManager.gdm.autoSuspend = false;

  services.redshift.enable = lib.mkForce false;
  services.tailscale.enable = true;

  boot.supportedFilesystems = [ "zfs" ];
  boot.zfs.forceImportRoot = false;
  networking.hostId = "9cd45734";
  services.zfs.autoScrub.enable = true;
  boot.zfs.extraPools = [ "array" ];

  networking.hostName = "titanic"; # Define your hostname.

  # sudo iptables -t nat -A POSTROUTING -o enp9s0 -j MASQUERADE # temporary fix
  # Install Instance Identity plugin
  # Add agent with matching name

  services.jenkins-agent = {
    enable = true;
    controllerUrl = "http://127.0.0.1:8088";
  };

  environment.systemPackages = with pkgs; [
    docker-compose
    libvirt
  ];

  # not working with plex
  hardware.nvidia-container-toolkit.enable = true;
  hardware.graphics.enable32Bit = true;
  virtualisation.docker = {
    enable = true;
    # enableNvidia = true;
  };

  virtualisation.libvirtd = {
    enable = true;
    # allowedBridges = [ "virbr0" ];
  };

  services.x2goserver = {
    enable = true;
    # build is currently broken in stable
    package = pkgs.unstable.x2goserver;
  };

  services.xrdp.enable = true;
  services.xrdp.defaultWindowManager = "${pkgs.awesomeWithWidgets}/bin/awesome";
  services.xrdp.openFirewall = true;

  # Legacy media path to match system.stateVersion 23.05.
  services.tandoor-recipes.extraConfig.MEDIA_ROOT = "/var/lib/tandoor-recipes";

  services.nix-serve = {
    enable = true;
    secretKeyFile = "/var/cache-priv-key.pem";
  };

  services.sunshine = {
    enable = true;
    autoStart = true;
    capSysAdmin = true;
    openFirewall = true;
  };

  # Required to serve as a remote nix builder
  services.openssh.settings.PermitRootLogin = lib.mkForce "prohibit-password";

  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia.open = true; # required for RTX?
  hardware.graphics.enable = true;
  nixpkgs.config.cudaSupport = true;

  services.huggingface-models = {
    enable = true;
    directory = "/array/models";
    user = "averdow";
    group = "users";
    models = {
      "qwen3.8-27b" = {
        repo = "unsloth/Qwen3.8-27B-GGUF";
        file = "Qwen3.8-27B-UD-Q4_K_XL.gguf";
      };
      "qwen2.5-vl-3b" = {
        repo = "ggml-org/Qwen2.5-VL-3B-Instruct-GGUF";
        file = "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf";
      };
      "qwen2.5-vl-3b-mmproj" = {
        repo = "ggml-org/Qwen2.5-VL-3B-Instruct-GGUF";
        file = "mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf";
      };
      "qwen2.5-vl-7b" = {
        repo = "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF";
        file = "Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf";
      };
      "qwen2.5-vl-7b-mmproj" = {
        repo = "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF";
        file = "mmproj-Qwen2.5-VL-7B-Instruct-f16.gguf";
      };
    };
  };

  # manpage
  services.llama-swap = {
    enable = true;
    openFirewall = true;
    port = 11433;
    package = pkgs.llama-swap;
    listenAddress = "0.0.0.0";
    settings =
      let
        llama-cpp = pkgs.llama-cpp.override { 
		cudaSupport = true; 
	};
        llama-server = lib.getExe' llama-cpp "llama-server";
        modelPath = model: config.services.huggingface-models.modelPaths.${model};
        modelArgs = "--temp 1.0 --top-p 0.95 --top-k 20";
      in
      {
        models = {
          "qwen2.5-vl-3b" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen2.5-vl-3b"} --mmproj ${modelPath "qwen2.5-vl-3b-mmproj"} ${modelArgs} -c 8192 --jinja --no-webui";
          };
          "qwen2.5-vl-7b" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen2.5-vl-7b"} --mmproj ${modelPath "qwen2.5-vl-7b-mmproj"} ${modelArgs} -c 8192 --jinja --no-webui";
          };
          "qwen3.8-27b-8k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 8192 --no-webui";
          };
          # 16k is used by Home Assistant Assist. Jinja enables tool/function
          # calling and thinking is disabled to keep spoken replies fast.
          "qwen3.8-27b-16k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 16384 --no-webui --jinja --reasoning off";
          };
          "qwen3.8-27b-32k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 32768 --no-webui";
          };
          "qwen3.8-27b-64k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 65536 --no-webui";
          };
          "qwen3.8-27b-128k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 131072 --no-webui";
          };
          "qwen3.8-27b-262k" = {
            cmd = "${llama-server} --port \${PORT} -m ${modelPath "qwen3.8-27b"} ${modelArgs} -c 262144 --no-webui";
          };
        };
      };
  };

  services.samba = {
    enable = true;
    openFirewall = true;
    settings = {
      global = {
        "workgroup" = "WORKGROUP";
        "server string" = "titanic";
        "netbios name" = "titanic";
        security = "user";
        #use sendfile = yes;
        #max protocol = smb2;
        # note: localhost is the ipv6 localhost ::1
        "hosts allow" = "10.44.12. 127.0.0.1 localhost";
        "hosts deny" = "0.0.0.0/0";
        "guest account" = "nobody";
        "map to guest" = "bad user";
      };
      consume = {
        path = "/home/averdow/containers/paperless/consume";
        browseable = "no";
        "read only" = "no";
        "guest ok" = "no";
        "create mask" = "0644";
        "directory mask" = "0755";
      };
    };
  };

  boot.kernel.sysctl = {
    "net.ipv4.ip_forward" = 1;
  };

  networking.networkmanager.unmanaged = [ "interface-name:ve-*" ];
  containers.jenkins = {
    config =
      { pkgs, ... }:
      {
        services.jenkins = {
          enable = true;
          port = 8088;
          packages = with pkgs; [
            git
            openssh
          ];
          extraJavaOptions = [
            "-Djenkins.model.Jenkins.slaveAgentPort=50000" # For JNLP agents
            "-Dorg.jenkinsci.plugins.durabletask.BourneShellScript.LAUNCH_DIAGNOSTICS=true"
          ];
        };
        networking.firewall.allowedTCPPorts = [
          8088
          50000
        ];
        networking.resolvconf.enable = false;
        system.stateVersion = "23.05";
      };
    autoStart = true;
    restartIfChanged = true;
    privateNetwork = false;
    bindMounts = {
      # "/nix" = { hostPath = "/nix"; };
      "/var/lib/jenkins" = {
        hostPath = "/home/averdow/services/jenkins";
        isReadOnly = false;
      };
      "/etc/resolv.conf" = {
        hostPath = "/etc/resolv.conf";
        isReadOnly = true;
      };
    };
  };

  services.prometheus = {
    enable = true;
    port = 9090;
    exporters = {
      node = {
        enable = true;
        enabledCollectors = [ "systemd" ];
        port = 9100;
      };
    };
    scrapeConfigs = [
      {
        job_name = "node";
        static_configs = [
          {
            targets = [ "localhost:9100" ];
          }
        ];
      }
      {
        job_name = "ha";
        metrics_path = "/api/prometheus";
        static_configs = [
          {
            targets = [ "homeassistant.verdow.lan:8123" ];
          }
        ];
      }
    ];
  };

  nixpkgs.config.permittedInsecurePackages = [
    "python3.12-ecdsa-0.19.1"
    "qtwebengine-5.15.19"
  ];

  services.esphome = {
    # package = pkgs.unstable.esphome;
    enable = true;
    address = "0.0.0.0";
    openFirewall = true;
    usePing = true;
  };

  services.grafana = {
    enable = false;
    settings = {
      server = {
        http_addr = "0.0.0.0";
        http_port = 3000;
        domain = "localhost";
      };
    };
  };

  # Wyoming services
  services.wyoming = {
    faster-whisper = {
      servers = {
        main = {
          enable = true;
          device = "cuda";
          model = "large-v3";
          uri = "tcp://0.0.0.0:10300";
          language = "en";
        };
      };
    };
    piper = {
      servers = {
        main = {
          enable = true;
          voice = "en-us-ryan-medium";
          uri = "tcp://0.0.0.0:10200";
        };
      };
    };
  };

  networking.firewall.allowedTCPPorts = [
    8080
    443
    135
    32400
    9080
    80
    5000
    8088
    50000
    9090
    3000
    9100
    10200
    10300
  ];

  home-manager = {
    extraSpecialArgs = { inherit inputs outputs; };
    users = {
      averdow = import ./home.nix;
    };
  };

  system.stateVersion = "23.05"; # Did you read the comment?
}
