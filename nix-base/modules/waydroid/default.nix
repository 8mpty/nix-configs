{ config, lib, pkgs, ... }:

let
  cfg = config.virtualisation.waydroidService;
in
{
  options.virtualisation.waydroidService.enable =
    lib.mkEnableOption "Waydroid";

  config = lib.mkIf cfg.enable {
    virtualisation.waydroid.enable = true;
    virtualisation.waydroid.package = pkgs.waydroid-nftables;
    
    networking.nftables.enable = true;

	  # If graphic/blank screen issues:
    # edit /var/lib/waydroid/waydroid_base.prop
    # ro.hardware.gralloc=default
    # ro.hardware.egl=swiftshader
  };
}
