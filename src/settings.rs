use serde::{Deserialize, Serialize};
use std::path::PathBuf;

fn zero() -> i32 {
    0
}

#[derive(Serialize, Deserialize, Clone, PartialEq)]
#[serde(default)]
pub struct Settings {
    #[serde(default = "zero")]
    pub ver: i32,
    pub theme: i32, // 0 dark blue, 1 black, 2 light
    pub glass: bool,
    pub blur: f32,    // acrylic tint strength 0..255
    pub opacity: f32, // background image opacity
    pub scale: f32,
    pub cl: f32,
    pub cr: f32,
    pub ct: f32,
    pub cb: f32,
    pub radius: f32,
    pub fs_num: f32,
    pub fs_name: f32,
    pub fs_month: f32,
    pub fs_year: f32,
    pub c_num: String,
    pub c_name: String,
    pub c_month: String,
    pub c_year: String,
    pub lock: bool,
    pub startup: bool,
    pub style: i32, // text style 0..3
    pub has_pos: bool,
    pub x: i32,
    pub y: i32,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            ver: 5, theme: 0, glass: false, blur: 160.0, opacity: 1.0, scale: 1.0,
            cl: 0.0, cr: 0.0, ct: 0.0, cb: 0.0, radius: 22.0,
            fs_num: 30.0, fs_name: 12.0, fs_month: 16.0, fs_year: 10.0,
            c_num: "#FFFFFF".into(), c_name: "#7FB2FF".into(),
            c_month: "#FFFFFF".into(), c_year: "#9AA5B1".into(),
            lock: false, startup: false, style: 0, has_pos: false, x: 0, y: 0,
        }
    }
}

#[allow(dead_code)]
fn home() -> PathBuf {
    PathBuf::from(std::env::var("HOME").or_else(|_| std::env::var("USERPROFILE")).unwrap_or_else(|_| ".".into()))
}

fn config_dir() -> PathBuf {
    #[cfg(windows)]
    let base = std::env::var("APPDATA").map(PathBuf::from).unwrap_or_else(|_| home());
    #[cfg(target_os = "macos")]
    let base = home().join("Library/Application Support");
    #[cfg(all(unix, not(target_os = "macos")))]
    let base = std::env::var("XDG_CONFIG_HOME").map(PathBuf::from).unwrap_or_else(|_| home().join(".config"));
    base.join("EthioWidget")
}

impl Settings {
    pub fn load() -> Self {
        let mut s: Settings = std::fs::read_to_string(config_dir().join("settings.json"))
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default();
        if s.ver < 5 {
            // older file: adopt the new pill design defaults
            let d = Settings::default();
            s.cr = d.cr; s.radius = d.radius;
            s.fs_num = d.fs_num; s.fs_name = d.fs_name; s.fs_month = d.fs_month; s.fs_year = d.fs_year;
            s.c_num = d.c_num; s.c_name = d.c_name; s.c_month = d.c_month; s.c_year = d.c_year;
            s.ver = 5;
        }
        s
    }
    pub fn save(&self) {
        let d = config_dir();
        let _ = std::fs::create_dir_all(&d);
        if let Ok(j) = serde_json::to_string_pretty(self) {
            let _ = std::fs::write(d.join("settings.json"), j);
        }
    }
}

pub fn set_autostart(enable: bool) {
    let exe = match std::env::current_exe() {
        Ok(p) => p.to_string_lossy().to_string(),
        Err(_) => return,
    };
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const KEY: &str = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run";
        let mut c = std::process::Command::new("reg");
        if enable {
            c.args(["add", KEY, "/v", "EthioWidget", "/t", "REG_SZ", "/d", &format!("\"{}\"", exe), "/f"]);
        } else {
            c.args(["delete", KEY, "/v", "EthioWidget", "/f"]);
        }
        let _ = c.creation_flags(0x0800_0000).output();
    }
    #[cfg(target_os = "macos")]
    {
        let p = home().join("Library/LaunchAgents/com.ethiowidget.app.plist");
        if enable {
            let _ = std::fs::create_dir_all(p.parent().unwrap());
            let _ = std::fs::write(&p, format!(
                "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n<plist version=\"1.0\"><dict><key>Label</key><string>com.ethiowidget.app</string><key>ProgramArguments</key><array><string>{}</string></array><key>RunAtLoad</key><true/></dict></plist>\n", exe));
        } else {
            let _ = std::fs::remove_file(p);
        }
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        let base = std::env::var("XDG_CONFIG_HOME").map(PathBuf::from).unwrap_or_else(|_| home().join(".config"));
        let p = base.join("autostart/ethiowidget.desktop");
        if enable {
            let _ = std::fs::create_dir_all(p.parent().unwrap());
            let _ = std::fs::write(&p, format!("[Desktop Entry]\nType=Application\nName=EthioWidget\nExec=\"{}\"\nX-GNOME-Autostart-enabled=true\n", exe));
        } else {
            let _ = std::fs::remove_file(p);
        }
    }
}
