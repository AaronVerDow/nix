{
  lib,
  python3Packages,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  libadwaita,
}:
python3Packages.buildPythonApplication {
  pname = "volume-mixer";
  version = "0.1.0";
  format = "other";

  src = ./.;

  nativeBuildInputs = [
    wrapGAppsHook4
    gobject-introspection
  ];

  buildInputs = [
    gtk4
    libadwaita
  ];

  dependencies = [
    python3Packages.pygobject3
    python3Packages.pulsectl
  ];

  dontWrapGApps = true;

  installPhase = ''
    runHook preInstall

    install -Dm755 volume_mixer.py $out/bin/volume-mixer
    install -Dm644 volume-mixer.desktop \
      $out/share/applications/com.averdow.VolumeMixer.desktop

    runHook postInstall
  '';

  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
  '';

  meta = with lib; {
    description = "Minimal PipeWire volume mixer with one output picker and master/per-app sliders";
    homepage = "https://github.com/averdow/nix";
    license = licenses.mit;
    maintainers = with maintainers; [averdow];
    mainProgram = "volume-mixer";
    platforms = platforms.linux;
  };
}
