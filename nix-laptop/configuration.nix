{ config, lib, pkgs, vars, ... }:

let

	username = vars.username;
	homeDir = "/home/${username}";
  hostname = vars.hostname;
  timezone = vars.timezone;
  locale = vars.locale;
  
  qtile-fixed = pkgs.python313Packages.qtile.override {
    wlroots = pkgs.wlroots;
  };

  qtile-extras-fixed = pkgs.python313Packages.qtile-extras.override {
    qtile = qtile-fixed;
  };  

in

{
  imports =
    [
      ./hardware-configuration.nix
    ];

  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nixpkgs.config.allowUnfree = true;
  
  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;
  boot.kernelPackages = pkgs.linuxPackages_latest;

  networking.hostName = "${hostname}";
	networking.networkmanager.enable = true;
	networking.firewall = {
		enable = true;
		allowedTCPPorts = [ 22 80 443 ];
		# allowedUDPPorts = [ { from = 4000; to = 4007; } { from = 8000; to = 8010; }  ]; # Example UDP Ports
	};

  hardware.bluetooth.enable = true;

  time.timeZone = "${timezone}";
  i18n.defaultLocale = "${locale}";

  virtualisation.vmware.guest.enable = true;
  virtualisation.libvirtd.enable = true;
  virtualisation.spiceUSBRedirection.enable = true;
  
  services = {
  	cups.enable = true;
  	libinput.enable = true;
  	openssh.enable = true;
  	dunst.enable = true;
  	blueman.enable = true;
  	gnome.gnome-keyring.enable = true;
  	flatpak.enable = true;
  	upower.enable = true;
  	power-profiles-daemon.enable = true;
  	dbus.packages = [ pkgs.gnome-keyring pkgs.gcr ];

  	displayManager = {
  		ly.enable = true;
  		ly.x11Support = true;
  	};

  	pipewire = {
 			enable = true;
 	    pulse.enable = true;
 		};

  	xserver = {
  	  enable = true;
  	  # displayManager.startx.enable = true; # For TTY login
  	  autoRepeatDelay = 200;
  	  autoRepeatInterval = 35;
  	  updateDbusEnvironment = true;
  	  windowManager.qtile = {
  	    enable = true;
  	    package = qtile-fixed;
  	    extraPackages = python3Packages: [
  	      qtile-extras-fixed
  	      python3Packages.dbus-fast
  	      python3Packages.iwlib
  	    ];
  	  };
		};	
  };
  
  systemd = {
  	user = {
  	  services.xdg-user-dirs = {
				description = "Create XDG user directories";
				wantedBy = [ "default.target" ];
				serviceConfig = {
					Type = "oneshot";
					ExecStart = "${pkgs.xdg-user-dirs}/bin/xdg-user-dirs-update";
				};
  	  };
  	};
  };

  security.pam.services.login.enableGnomeKeyring = true;
  
  users.users."${username}" = {
    isNormalUser = true;
    extraGroups = [ "wheel" "libvirtd" ];
    packages = with pkgs; [
      tree
    ];
  };
  
  programs = {
  	mtr.enable = true;
  	gnupg.agent = {
  	  enable = true;
  	  enableSSHSupport = true;
  	};
  	nm-applet = {
  		enable = true;
  		indicator = true;
  	};
  	thunar.enable = true;
  	virt-manager.enable = true;
  	git.enable = true;
  };

  environment.systemPackages = with pkgs; [
    wget
    kitty
    micro
    btop
    fastfetch
    acpi
    unzip
    nsxiv
    mpv
    bat
    networkmanagerapplet
    polkit_gnome
    pamixer
    pavucontrol
    powermode-indicator
    brightnessctl
    uv
    adwaita-icon-theme
    gnome-themes-extra
    xdg-utils
    xdg-user-dirs
    xdg-desktop-portal
    xdg-desktop-portal-gtk
    xsecurelock
  ];

  xdg = {
		autostart.enable = true;
		portal = {
			enable = true;
			extraPortals = [
				pkgs.xdg-desktop-portal
				pkgs.xdg-desktop-portal-gtk
			];
			config.common.default = "gtk";
		};
  };

  fonts.packages = with pkgs; [
  	nerd-fonts.jetbrains-mono
  ];

  system.stateVersion = "26.05";
}