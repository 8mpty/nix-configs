{ config, lib, pkgs, ... }:

let
  cfg = config.desktop.gnome;
in

{
  options.desktop.gnome.enable =
    lib.mkEnableOption "GNOME desktop environment";

  config = lib.mkIf cfg.enable {
    services.displayManager.gdm.enable = true;
    services.desktopManager.gnome.enable = true;

    services.udev.packages = with pkgs; [
      gnome-settings-daemon
    ];

    environment.systemPackages = with pkgs; [
      gnomeExtensions.appindicator
      adwaita-icon-theme
      wl-clipboard
      btop
    ];
  };
}
