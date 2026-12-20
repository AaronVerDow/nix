# This file defines overlays
{inputs, ...}: {
  # This one brings our custom packages from the 'pkgs' directory
  additions = final: _prev: import ../pkgs final.pkgs;

  # This one contains whatever you want to overlay
  # You can change versions, add patches, set compilation flags, anything really.
  # https://nixos.wiki/wiki/Overlays
  modifications = final: prev: {
    awesome = prev.awesome.overrideAttrs (_oldAttrs: {
      # Adds Composite/Damage-based systray rendering so tray icons blend with
      # a transparent bar (beautiful.systray_skip_bg).
      # Related upstream work: https://github.com/awesomeWM/awesome/pull/3664
      # ("Systray composition support", open since 2022; also issue #363).
      # Built from the fork branch until it is merged upstream.
      src = inputs.awesome-src;
      # The fork is based on current upstream master, which already includes
      # the fixes nixpkgs applies to the 4.3 release.
      patches = [ ];
      postPatch = ''
        substituteInPlace tests/examples/_postprocess.lua \
          --replace-fail '#!/usr/bin/env lua' '#!${final.lua}/bin/lua'
      '';
    });
  };

  # When applied, the unstable nixpkgs set (declared in the flake inputs) will
  # be accessible through 'pkgs.unstable'
  unstable-packages = final: _prev: let
    unstable = import inputs.nixpkgs-unstable {
      system = final.stdenv.hostPlatform.system;
      config.allowUnfree = true;
    };
  in {
    inherit unstable;
  };
}
