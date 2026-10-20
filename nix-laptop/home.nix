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
# 	home.file.".xinitrc" = { # For TTY Login
# 		executable = true;
# 			text = ''
# 		    if [ -z "$DBUS_SESSION_BUS_ADDRESS" ]; then
# 		      eval $(dbus-launch --exit-with-session --sh-syntax)
# 		    fi
# 
# 		    systemctl --user import-environment DISPLAY XAUTHORITY
# 
# 		    if command -v dbus-update-activation-environment >/dev/null 2>&1; then
# 		      dbus-update-activation-environment --systemd DISPLAY XAUTHORITY
# 		    fi
# 
# 		    # Start Qtile
# 		    exec qtile start		
# 	    '';
# 	};
	programs.bash = {
		enable = true;
		shellAliases = {
			btw = "echo I use NixOS, btw";
			nrs = "sudo nixos-rebuild switch --flake '/etc/nixos#${hostname}'";
			la = "ls -la";
			hi = "echo Hello World";
		};
		# bashrcExtra = '' # For TTY Login
		# if [ -z "$DISPLAY" ] &&
	 #       [ "$(tty)" = "/dev/tty1" ] &&
	 #       [ -z "$SSH_CONNECTION" ]; then
	 #      exec startx
	 #    fi
		# '';
	};

	services = {
	  flameshot = {
	    enable = true;
	 	  settings = {
		    General = {
			  showStartupLaunchMessage = false;
			};
		  };
	  };
	  flatpak = {
	  	packages = [
	  	  "org.videolan.VLC"
	  	  "net.waterfox.waterfox"
	  	];
	  };
	};

	home.packages = with pkgs;[
		vscode
		flutter
		nodejs
		vitejs
		android-tools
		github-desktop
		rofi
		mullvad-vpn
		mousepad
		# obs-studio
	];
}
