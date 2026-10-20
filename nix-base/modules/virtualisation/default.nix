{ config, lib, ... }:

let
  cfg = config.virtualisation.virtualisation;
in
{
  options.virtualisation.virtualisation.enable =
    lib.mkEnableOption "Virtualisation support";

  config = lib.mkIf cfg.enable {
    virtualisation.vmware.guest.enable = true;
    virtualisation.libvirtd.enable = true;
    virtualisation.spiceUSBRedirection.enable = true;
  };
}
