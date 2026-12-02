# My NixOS Flake & Dotfiles

* AwesomeWM
* Dark mode + transparency
* Touchscreen support
  * Gestures
    * Rotate Screen
    * Open Onscreen keyboard
    * Open Launcher
* Titlebars on floating windows
* Firefox customized to match AwesomeWM
* Sticky wallpaper rotator
* Neovim as IDE
* Custom thumbnail generators
  * xcf
  * stl
  * scad
  * pdf
  * webm
  * text file previews, with syntax highlighting
* Pop up scientific calculator
* Customized key input
  * Hold ; for vim keybindings
  * Key chord to disable built in laptop keyboard so a Bluetooth keyboard can be placed on top
* Desktop launchers that can load rarely used programs on the fly using Nix
* AppArmor (experimental)
* Personal binary cache for building packages, served through Tailscale
* Shell:
  * Show onefetch when entering a new git repository 
  * ls when entering a directory
  * Eternal bash history
* CAD development:
  * Render scripts for OpenSCAD
  * Automatically open previews when editing OpenSCAD scripts
* Writing:
  * Rendering scripts for Bookdown and LaTeX
  * Git aware word count graph for Bookdown projects
  * Bones Writer - simple writer with no editing capacity for writing in a flow state
  * Command line PDF viewer

<!-- BEGIN GENERATED KEYMAPS -->
## Keymaps

These diagrams are generated with [keymap-drawer](https://github.com/caksoylar/keymap-drawer) from the live kanata and awesomewm configs. Regenerate them after changing either config:

```sh
bin/generate-keymaps.py
```

All diagrams use a 60% ANSI layout. Bindings on keys outside that layout (numpad, arrows, media, Print, and mouse buttons) are omitted. The disabled kanata layer is not illustrated. Remapped and bound keys are highlighted, and the keys held to activate a layer (left modifiers for awesomewm, `;` for kanata vimnav) are highlighted in red.

### Kanata

The kanata config is split across `kanata.kbd`, `internal_alias.kbd`, and `external_alias.kbd`. Aliased keys show the resolved action; where the internal and external alias files differ, both are listed.

#### default

Base layer. On internal keyboards Q/P form a chord for the disabled layer; external keyboards keep Q/P.

![kanata default layer](docs/keymaps/kanata-default.svg)

#### vimnav

Hold `;` (tap-hold) for vim-style navigation and editing.

![kanata vimnav layer](docs/keymaps/kanata-vimnav.svg)

### AwesomeWM

`Mod4` is mapped to `Super`. Keys are grouped by modifier set.

#### Super

![awesomewm Super bindings](docs/keymaps/awesome-super.svg)

#### Super+Shift

![awesomewm Super+Shift bindings](docs/keymaps/awesome-super-shift.svg)

#### Super+Ctrl

![awesomewm Super+Ctrl bindings](docs/keymaps/awesome-super-ctrl.svg)

#### Super+Ctrl+Shift

![awesomewm Super+Ctrl+Shift bindings](docs/keymaps/awesome-super-ctrl-shift.svg)

#### Alt

![awesomewm Alt bindings](docs/keymaps/awesome-alt.svg)

#### Alt+Shift

![awesomewm Alt+Shift bindings](docs/keymaps/awesome-alt-shift.svg)
<!-- END GENERATED KEYMAPS -->

# Import Chain

* flake.nix
  * pkgs/
  * overlays/
  * modules/
  * hosts/${hostname}/configuration.nix
    * hosts/${hostname}/hardware-configuration.nix
    * common/configuration.nix
      * common/apparmor/
    * common/x/configuration.nix
    * hosts/${hostname}/home.nix
      * common/home.nix
        * nvim/nvim.nix
        * prose/prose.nix
      * common/x/home.nix
        * firefox/firefox.nix
