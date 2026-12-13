use crate::Result;
use serde::{Deserialize, Serialize};
use tauri::WebviewWindow;

#[cfg(target_os = "macos")]
pub const COPY_DENIED: &str = "Allow Accessibility for this copy of TTS Studio to read selections.";

#[derive(Serialize)]
pub struct Access {
    accessibility: bool,
    post_events: bool,
    input_monitoring: bool,
    app_path: String,
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    Accessibility,
    InputMonitoring,
    Reveal,
    Restart,
}

#[cfg(target_os = "macos")]
mod mac {
    use super::*;
    use std::path::{Path, PathBuf};

    #[link(name = "ApplicationServices", kind = "framework")]
    extern "C" {
        fn AXIsProcessTrusted() -> u8;
    }
    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGPreflightListenEventAccess() -> bool;
        fn CGPreflightPostEventAccess() -> bool;
    }

    fn running_copy(exe: &Path) -> &Path {
        exe.ancestors()
            .find(|p| p.extension().is_some_and(|e| e == "app"))
            .unwrap_or(exe)
    }

    fn path() -> Result<PathBuf> {
        std::env::current_exe()
            .map(|exe| running_copy(&exe).to_owned())
            .map_err(|e| e.to_string())
    }

    pub fn copy_access() -> (bool, bool) {
        unsafe { (AXIsProcessTrusted() != 0, CGPreflightPostEventAccess()) }
    }

    pub fn check() -> Result<Access> {
        // Read effective access for *this process*. None of these calls prompts.
        let (accessibility, post_events) = copy_access();
        Ok(Access {
            accessibility,
            post_events,
            input_monitoring: unsafe { CGPreflightListenEventAccess() },
            app_path: path()?.to_string_lossy().into_owned(),
        })
    }

    pub fn open(action: Action) -> Result<()> {
        let mut open = std::process::Command::new("/usr/bin/open");
        match action {
            Action::Accessibility => open.arg(
                "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
            ),
            Action::InputMonitoring => open
                .arg("x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"),
            Action::Reveal => open.arg("-R").arg(path()?),
            Action::Restart => return Err("Invalid destination".into()),
        };
        match open.status() {
            Ok(status) if status.success() => Ok(()),
            _ => Err("Could not open the requested location. Use the steps below.".into()),
        }
    }

    #[test]
    fn checks_effective_access_without_requesting_it() {
        let status = check().unwrap();
        assert!(Path::new(&status.app_path).is_absolute());
        // The test runner may have either grant. Monitoring alone must never
        // authorize sending Copy, and missing monitoring must not block it.
        let expected = if status.accessibility && status.post_events {
            Ok(())
        } else {
            Err(COPY_DENIED.to_owned())
        };
        assert_eq!(require_copy_access(), expected);
    }

    #[test]
    fn finds_bundle_or_unbundled_executable() {
        let app = Path::new("/Applications/TTS Studio.app");
        assert_eq!(running_copy(&app.join("Contents/MacOS/tts-studio")), app);
        let dev = Path::new("/tmp/target/debug/tts-studio");
        assert_eq!(running_copy(dev), dev);
    }
}

#[cfg(target_os = "macos")]
pub fn require_copy_access() -> Result<()> {
    match mac::copy_access() {
        (true, true) => Ok(()),
        _ => Err(COPY_DENIED.into()),
    }
}

fn main_window(window: &WebviewWindow) -> Result<()> {
    if window.label() == "main" {
        Ok(())
    } else {
        Err("Open Settings in the main window.".into())
    }
}

#[tauri::command]
pub fn permission_status(window: WebviewWindow) -> Result<Option<Access>> {
    main_window(&window)?;
    #[cfg(target_os = "macos")]
    return mac::check().map(Some);
    #[cfg(not(target_os = "macos"))]
    Ok(None)
}

#[tauri::command]
pub async fn permission_action(window: WebviewWindow, action: Action) -> Result<()> {
    main_window(&window)?;
    #[cfg(target_os = "macos")]
    {
        use tauri::Manager;
        if matches!(action, Action::Restart) {
            window.app_handle().request_restart();
            return Ok(());
        }
        tokio::task::spawn_blocking(move || mac::open(action))
            .await
            .map_err(|e| e.to_string())?
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = action;
        Err("These privacy controls are available on macOS.".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn restricts_system_actions_to_known_destinations() {
        for name in ["accessibility", "input_monitoring", "reveal", "restart"] {
            assert!(serde_json::from_value::<Action>(serde_json::json!(name)).is_ok());
        }
        for name in [
            "file:///tmp/example",
            "https://example.com",
            "reset",
            "allow",
        ] {
            assert!(serde_json::from_value::<Action>(serde_json::json!(name)).is_err());
        }
    }
}
