{
  pkgs,
  lib,
  ...
}: let
  portal = "https://auth.verdow.lan";
  authzEndpoint = "http://127.0.0.1:9091/api/authz/auth-request";
  caCert = "/var/lib/internal-ca/wildcard.crt";
  caKey = "/var/lib/internal-ca/wildcard.key";
  stateDir = "/var/lib/authelia-main";

  tlsRedirect = {
    forceSSL = true;
    sslCertificate = caCert;
    sslCertificateKey = caKey;
  };

  tlsAdd = {
    addSSL = true;
    sslCertificate = caCert;
    sslCertificateKey = caKey;
  };

  authzLocation = {
    extraConfig = ''
      internal;
      auth_request off;
      proxy_pass ${authzEndpoint};
      proxy_set_header X-Original-Method $request_method;
      proxy_set_header X-Original-URL $scheme://$host$request_uri;
      proxy_set_header X-Forwarded-For $remote_addr;
      proxy_set_header Content-Length "";
      proxy_set_header Connection "";
      proxy_pass_request_body off;
      proxy_http_version 1.1;
    '';
  };

  authzRequest = ''
    auth_request /internal/authelia/authz;
    auth_request_set $redirection_url $upstream_http_location;
    auth_request_set $user $upstream_http_remote_user;
    auth_request_set $groups $upstream_http_remote_groups;
    auth_request_set $email $upstream_http_remote_email;
    auth_request_set $name $upstream_http_remote_name;
    proxy_set_header Remote-User $user;
    proxy_set_header Remote-Groups $groups;
    proxy_set_header Remote-Email $email;
    proxy_set_header Remote-Name $name;
    error_page 401 =302 $redirection_url;
  '';
in {
  options.verdow.sso = {
    tls = lib.mkOption {
      type = lib.types.attrs;
      readOnly = true;
      default = tlsRedirect;
    };
    tlsAdd = lib.mkOption {
      type = lib.types.attrs;
      readOnly = true;
      default = tlsAdd;
    };
    authzLocation = lib.mkOption {
      type = lib.types.attrs;
      readOnly = true;
      default = authzLocation;
    };
    authzRequest = lib.mkOption {
      type = lib.types.str;
      readOnly = true;
      default = authzRequest;
    };
  };

  config = {
    services.authelia.instances.main = {
      enable = true;
      secrets = {
        jwtSecretFile = "${stateDir}/jwt_secret";
        sessionSecretFile = "${stateDir}/session_secret";
        storageEncryptionKeyFile = "${stateDir}/storage_key";
      };
      settings = {
        theme = "dark";
        log.level = "info";
        server.address = "tcp://127.0.0.1:9091";
        totp.issuer = "verdow.lan";
        authentication_backend.file.path = "${stateDir}/users_database.yml";
        access_control = {
          default_policy = "deny";
          rules = [
            {
              domain = "auth.verdow.lan";
              policy = "bypass";
            }
            {
              domain = "ca.verdow.lan";
              policy = "bypass";
            }
            {
              domain = "*.verdow.lan";
              policy = "one_factor";
            }
          ];
        };
        session = {
          name = "authelia_session";
          expiration = "1h";
          inactivity = "5m";
          cookies = [
            {
              domain = "verdow.lan";
              authelia_url = portal;
            }
          ];
        };
        storage.local.path = "${stateDir}/db.sqlite3";
        notifier.filesystem.filename = "${stateDir}/notification.txt";
      };
    };

    systemd.services.authelia-init = {
      description = "Generate Authelia secrets and the initial admin user";
      wantedBy = ["multi-user.target"];
      before = ["authelia-main.service"];
      path = [
        pkgs.coreutils
        pkgs.openssl
        pkgs.authelia
      ];
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = pkgs.writeShellScript "authelia-init" ''
          set -euo pipefail
          dir=${stateDir}
          umask 077
          install -d -m 0700 -o authelia-main -g authelia-main "$dir"

          gen_secret() {
            if [ ! -s "$1" ]; then
              openssl rand -base64 64 | tr -d '\n' > "$1"
            fi
          }
          gen_secret "$dir/jwt_secret"
          gen_secret "$dir/session_secret"
          gen_secret "$dir/storage_key"

          if [ ! -s "$dir/users_database.yml" ]; then
            out=$(authelia crypto hash generate argon2 --random --random.length 32 --no-confirm)
            pw=""
            digest=""
            while IFS= read -r line; do
              case "$line" in
                "Random Password: "*) pw=''${line#Random Password: } ;;
                "Digest: "*) digest=''${line#Digest: } ;;
              esac
            done <<< "$out"
            if [ -z "$pw" ] || [ -z "$digest" ]; then
              echo "failed to parse authelia password output" >&2
              exit 1
            fi
            printf '%s\n' "$pw" > "$dir/initial-password"
            cat > "$dir/users_database.yml" <<EOF
          users:
            averdow:
              displayname: Aaron Verdow
              password: "$digest"
              email: aaron@verdow.com
              groups:
                - admins
          EOF
          fi

          chown -R authelia-main:authelia-main "$dir"
          chmod 0600 "$dir"/jwt_secret "$dir"/session_secret "$dir"/storage_key "$dir"/initial-password
          chmod 0640 "$dir/users_database.yml"
        '';
      };
    };

    services.nginx.virtualHosts."auth.verdow.lan" =
      tlsRedirect
      // {
        locations."/" = {
          proxyPass = "http://127.0.0.1:9091";
          proxyWebsockets = true;
          recommendedProxySettings = true;
        };
      };
  };
}
