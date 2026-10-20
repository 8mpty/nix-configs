{ config, pkgs, vars, ... }:

let
	username = vars.username;
	hostname = vars.hostname;
	homeDir = "/home/${username}";
in

{
	home.username = username;
	home.homeDirectory = homeDir;
	home.stateVersion = "26.05";

	nix.settings.experimental-features = [ "nix-command" "flakes" ];
	
	programs.bash = {
		enable = true;
		shellAliases = {
			btw = "echo I use NixOS, btw";
			nrs = "sudo nixos-rebuild switch --flake '/etc/nixos#${hostname}'";
			la = "ls -la";
			hi = "echo Hello World";
			sm = "sudo micro";
			smd = "sudo mkdir";
		};
	};

	services = {
	  flatpak = {
	  	packages = [
	  	  "org.videolan.VLC"
	  	  "net.waterfox.waterfox"
	  	];
	  };
	};

	home.packages = with pkgs;[
		vscode
		android-tools
		github-desktop
		mullvad-vpn
		mousepad
		# obs-studio
	];
}
