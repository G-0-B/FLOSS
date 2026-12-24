{
  description = "FLOSSIOULLK Rose Forest – Holochain hApp dev environment";

  inputs = {
    # Holochain 0.6 line — bumped 2026-05-19 from main-0.4. See
    # FLOSS/docs/agent-memory/project/holochain-version-line-skew.md
    # for substrate-line decision context.
    holonix = {
      url = "github:holochain/holonix?ref=main-0.6";
      flake = true;
    };
    nixpkgs.follows = "holonix/nixpkgs";
  };

  outputs = inputs @ { holonix, nixpkgs, ... }:
    holonix.inputs.flake-parts.lib.mkFlake { inherit inputs; } {
      systems = builtins.attrNames holonix.devShells;

      perSystem = { system, pkgs, ... }: {
        devShells.default = pkgs.mkShell {
          inputsFrom = [ holonix.devShells.${system}.default ];
          packages = with pkgs; [
            nodejs_20
          ];

          shellHook = ''
            echo "FLOSSIOULLK Rose Forest dev shell"
            echo "  holochain: $(holochain --version 2>/dev/null || echo 'not found')"
            echo "  hc:        $(hc --version 2>/dev/null || echo 'not found')"
            echo "  rustc:     $(rustc --version)"
            echo ""
            echo "Build:  cargo build --release --target wasm32-unknown-unknown"
            echo "Pack:   hc dna pack dnas/rose_forest/workdir/"
            echo "        hc app pack workdir/"
            echo "Test:   cargo test --manifest-path tests/sweettest/Cargo.toml  (JS Tryorama retired; Rust Sweettest target; M14 replanned to Holochain 0.7.1)"
          '';
        };
      };
    };
}
