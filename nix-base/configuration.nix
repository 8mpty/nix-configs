{ config, lib, pkgs, vars, ... }:

let
  username = vars.username;
  hostname = vars.hostname;
  timezone = vars.timezone;
  locale = vars.locale;
  DE = "kde";
in

{
  imports =
    [
      ./hardware-configuration.nix
      ./modules
    ];
  
  # desktop.${DE}.enable = true;

  # virtualisation.waydroidService.enable = true;
  # virtualisation.virtualisation.enable = true;

  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nixpkgs.config.allowUnfree = true;

  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;
  boot.kernelPackages = pkgs.linuxPackages_latest;

  networking.hostName = hostname;
  networking.networkmanager.enable = true;
  networking.firewall.enable = true;
  networking.firewall.allowedTCPPorts = [ 22 80 443 ];
  #networking.firewall.allowedUDPPorts = [ { from = 4000; to = 4007; } { from = 8010; to = 8320; } ];

  # hardware.bluetooth.enable = true;

  time.timeZone = timezone;
  i18n.defaultLocale = locale;

  services.pipewire.enable = true;
  services.pipewire.pulse.enable = true;

  services.libinput.enable = true;
  services.openssh.enable = true;
  services.flatpak.enable = true;

  programs = {
  	virt-manager.enable = true;
  	git.enable = true;
  	nix-ld.enable = true;
  };
  
  users.users.${username} = {
    isNormalUser = true;
    extraGroups = [ "wheel" ];
    packages = with pkgs; [
      tree
    ];
  };

  environment.systemPackages = with pkgs; [
    wget
    micro
    fastfetch
    unzip
    uv
  ];

  system.stateVersion = "26.05";
}
