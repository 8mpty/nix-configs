{
	description = "My NixOS Flake";
	inputs = {
		nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
		home-manager = {
			url = "github:nix-community/home-manager/release-26.05";
			inputs.nixpkgs.follows = "nixpkgs";
		};
		nix-flatpak.url = "github:gmodena/nix-flatpak/?ref=latest";
	};
	outputs = { self, nixpkgs, home-manager, nix-flatpak, ... }: 
		let
			vars = import ./variables.nix;
		in
		
		{
		nixosConfigurations.${vars.hostname} = nixpkgs.lib.nixosSystem {
			system = "${vars.architecture}";
			specialArgs = {
			  inherit vars;
			};
			modules = [
				./configuration.nix
				home-manager.nixosModules.home-manager
				{
					home-manager = {
						extraSpecialArgs = {
			  			inherit vars;
						};
						useGlobalPkgs = true;
						useUserPackages = true;
						users.${vars.username} = import ./${vars.homeNixFile}.nix;
						backupFileExtension = "bak";
						sharedModules = [
						  nix-flatpak.homeManagerModules.nix-flatpak
						];
					};
				}
			];			
		};
	};
}
