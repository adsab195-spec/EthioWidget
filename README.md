# EthioWidget – Ethiopian calendar desktop pill (Rust + Slint)

- Drag = move (unless locked) · Double-click = toggle Settings · Right-click = month calendar · Tray menu (Windows/macOS)
- Build: `cargo build --release` (needs Rust stable). Output: `target/release/ethio-widget(.exe)`
- Settings JSON: `%APPDATA%\EthioWidget\settings.json` (or the OS config dir)
- Fonts/images are embedded in the binary from `Assets/`.
- Glass: Acrylic on Windows, Vibrancy on macOS. "Blur strength" sets the acrylic tint alpha (Windows
  does not expose a blur radius). Acrylic fills the full rectangle, so it ignores the rounded corners; it is off by default.
- Push to GitHub + CI build: double-click `update_repo.bat` (edit `REPO_URL` first).
