{ config, lib, pkgs, ... }:

let
  cfg = config.desktop.kde;
in
{
  options.desktop.kde.enable =
    lib.mkEnableOption "KDE Plasma desktop environment";

  config = lib.mkIf cfg.enable {
    services.desktopManager.plasma6.enable = true;
    services.displayManager.sddm.enable = true;
    services.displayManager.sddm.wayland.enable = true;

    environment.systemPackages = with pkgs; [
      # KDE Utilities
      kdePackages.discover
      kdePackages.kcalc
      kdePackages.kcharselect
      kdePackages.kclock
      kdePackages.kcolorchooser
      kdePackages.kolourpaint
      kdePackages.ksystemlog
      kdePackages.sddm-kcm
      kdiff3

      # Hardware / System Utilities
      kdePackages.isoimagewriter
      kdePackages.partitionmanager
      hardinfo2
      wayland-utils
      wl-clipboard
      xclip
    ];
    
    environment.plasma6.excludePackages = with pkgs; [
      kdePackages.kpat # Solitaire
    ];
  };
}
