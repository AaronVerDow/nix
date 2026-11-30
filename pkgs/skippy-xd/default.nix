{
  lib,
  stdenv,
  fetchFromGitHub,
  meson,
  ninja,
  pkg-config,
  xorgproto,
  libx11,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxft,
  libxrender,
  libxi,
  libxrandr,
  libxinerama,
  libjpeg,
  giflib,
  libpng,
  zlib,
  chipmunk,
}:

stdenv.mkDerivation (finalAttrs: {
  pname = "skippy-xd";
  version = "0.12.2";

  src = fetchFromGitHub {
    owner = "felixfung";
    repo = "skippy-xd";
    tag = "v2026.11.14";
    hash = "sha256-UTn1Rp6JbMFWqt13FwZwU4WDFf3yzRI3yDC838qQFxc=";
  };

  nativeBuildInputs = [
    meson
    ninja
    pkg-config
  ];

  patches = [ ./skippy-paging-range.patch ];

  # Upstream asks the compiler for "libgif", which meson turns into
  # "liblibgif"; the correct library name is "gif".
  postPatch = ''
    substituteInPlace meson.build --replace-fail "find_library('libgif'" "find_library('gif'"
  '';

  buildInputs = [
    xorgproto
    libx11
    libxcomposite
    libxdamage
    libxext
    libxfixes
    libxft
    libxrender
    libxi
    libxrandr
    libxinerama
    libjpeg
    giflib
    libpng
    zlib
    chipmunk
  ];

  meta = {
    description = "Expose-style compositing-based standalone window switcher";
    homepage = "https://github.com/felixfung/skippy-xd";
    license = lib.licenses.gpl2Plus;
    maintainers = with lib.maintainers; [ raskin ];
    platforms = lib.platforms.linux;
  };
})
