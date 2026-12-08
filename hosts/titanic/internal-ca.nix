{pkgs, ...}: let
  caDir = "/var/lib/internal-ca";

  generate = pkgs.writeShellScript "internal-ca-generate" ''
    set -euo pipefail
    dir=${caDir}
    umask 077
    ${pkgs.coreutils}/bin/install -d -m 0700 "$dir"

    if [ ! -s "$dir/root.key" ] || [ ! -s "$dir/root.crt" ]; then
      ${pkgs.openssl}/bin/openssl ecparam -name prime256v1 -genkey -noout -out "$dir/root.key"
      ${pkgs.openssl}/bin/openssl req -x509 -new -key "$dir/root.key" -days 3650 \
        -subj "/CN=Verdow Internal Root CA/O=Verdow" -out "$dir/root.crt" \
        -addext "basicConstraints=critical,CA:TRUE" \
        -addext "keyUsage=critical,keyCertSign,cRLSign" \
        -addext "subjectKeyIdentifier=hash" \
        -addext "nameConstraints=critical,permitted;DNS:.verdow.lan,permitted;DNS:verdow.lan"
      ${pkgs.coreutils}/bin/rm -f "$dir/wildcard.crt" "$dir/wildcard.key"
    fi

    if [ ! -s "$dir/wildcard.crt" ] || \
       ! ${pkgs.openssl}/bin/openssl x509 -checkend 2592000 -noout -in "$dir/wildcard.crt" >/dev/null 2>&1; then
      ${pkgs.openssl}/bin/openssl ecparam -name prime256v1 -genkey -noout -out "$dir/wildcard.key"
      ${pkgs.openssl}/bin/openssl req -new -key "$dir/wildcard.key" \
        -subj "/CN=*.verdow.lan" -out "$dir/wildcard.csr"
      ${pkgs.coreutils}/bin/cat > "$dir/leaf.ext" <<'EXT'
    basicConstraints=critical,CA:FALSE
    keyUsage=critical,digitalSignature
    extendedKeyUsage=serverAuth
    subjectAltName=DNS:*.verdow.lan,DNS:verdow.lan
    subjectKeyIdentifier=hash
    authorityKeyIdentifier=keyid,issuer
    EXT
      ${pkgs.openssl}/bin/openssl x509 -req -in "$dir/wildcard.csr" \
        -CA "$dir/root.crt" -CAkey "$dir/root.key" -CAcreateserial \
        -days 397 -extfile "$dir/leaf.ext" -out "$dir/wildcard.crt"
      ${pkgs.coreutils}/bin/rm -f "$dir/wildcard.csr" "$dir/leaf.ext"
    fi

    ${pkgs.coreutils}/bin/chmod 0600 "$dir/root.key" "$dir/wildcard.key"
    ${pkgs.coreutils}/bin/chmod 0644 "$dir/root.crt" "$dir/wildcard.crt"

    # Public copies for bootstrap download. Never expose the private keys.
    ${pkgs.coreutils}/bin/install -d -m 0755 /var/www/verdow
    ${pkgs.coreutils}/bin/install -m 0644 "$dir/root.crt" /var/www/verdow/verdow-root.crt
    ${pkgs.coreutils}/bin/install -m 0644 "$dir/wildcard.crt" /var/www/verdow/verdow-wildcard.crt
  '';
in {
  systemd.services.internal-ca = {
    description = "Generate the Verdow internal root CA and wildcard TLS certificate";
    wantedBy = ["multi-user.target"];
    before = ["nginx.service"];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = generate;
      ExecStartPost = "-${pkgs.systemd}/bin/systemctl reload nginx.service";
    };
  };

  systemd.timers.internal-ca = {
    wantedBy = ["timers.target"];
    timerConfig.OnCalendar = "daily";
  };

  # Bootstrap endpoint over plain HTTP so clients can install the root CA
  # before any HTTPS service becomes usable.
  services.nginx.virtualHosts."ca.verdow.lan" = {
    serverAliases = ["ca"];
    root = "/var/www/verdow";
    locations."/".extraConfig = "autoindex off;";
  };
}
