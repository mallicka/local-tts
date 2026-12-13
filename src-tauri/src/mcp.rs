//! Native-only token handling. The webview sees status, never the bearer token.
use crate::{models::local, root, Result};
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest, Sha256};
use std::fs;
use tauri::{Manager, WebviewWindow};
use uuid::Uuid;

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    Enable,
    Disable,
    CopyUrl,
    CopyToken,
    CopyConfig,
    OpenFolder,
}

#[derive(Deserialize)]
struct Connection {
    port: u16,
    digest: String,
}

fn vault() -> Result<keyring::Entry> {
    keyring::Entry::new("studio.tts.reader.mcp", "local-agent")
        .map_err(|_| "Cannot open the system credential vault.".into())
}

fn fingerprint(token: &str) -> String {
    format!("{:x}", Sha256::digest(token.as_bytes()))
}

fn prepare_token() -> Result<String> {
    if root().join("mcp.json").exists() {
        return Err("Turn off MCP before changing its connection.".into());
    }
    let token = format!("{}{}", Uuid::new_v4().simple(), Uuid::new_v4().simple());
    vault()?
        .set_password(&token)
        .map_err(|_| "Allow TTS Studio to save the MCP token in your system credential vault.")?;
    Ok(fingerprint(&token))
}

impl Connection {
    fn url(&self) -> String {
        format!("http://127.0.0.1:{}/mcp", self.port)
    }

    fn credentials(&self, token: String, config: bool) -> Result<String> {
        if fingerprint(&token) != self.digest {
            return Err("Token changed. Turn MCP off and on to issue a new token.".into());
        }
        if !config {
            return Ok(token);
        }
        let data = json!({"mcpServers":{"tts-studio":{
            "type":"http","url":self.url(),"headers":{"Authorization":format!("Bearer {token}")}
        }}});
        serde_json::to_string_pretty(&data)
            .map_err(|_| "Could not create the MCP configuration.".into())
    }
}

fn copy(action: Action) -> Result<()> {
    let connection: Connection = fs::read(root().join("mcp.json"))
        .ok()
        .and_then(|bytes| serde_json::from_slice(&bytes).ok())
        .ok_or("Enable MCP first.")?;
    let text = if matches!(action, Action::CopyUrl) {
        connection.url()
    } else {
        let token = vault()?.get_password().map_err(|_| {
            "Unlock your credential vault or turn MCP off and on to create a new token."
        })?;
        connection.credentials(token, matches!(action, Action::CopyConfig))?
    };
    let _capture = crate::clipboard::CAPTURE
        .lock()
        .map_err(|_| "Clipboard capture interrupted")?;
    arboard::Clipboard::new()
        .and_then(|mut clipboard| clipboard.set_text(text))
        .map_err(|_| "Clipboard unavailable. Try copying again.".into())
}

fn open_folder() -> Result<()> {
    let path = root().join("exports");
    if !path.exists() {
        fs::create_dir(&path).map_err(|_| "Could not create the audio folder.")?;
    }
    if path.is_symlink() || !path.is_dir() {
        return Err("The audio folder must be a local directory.".into());
    }
    #[cfg(target_os = "macos")]
    let opener = "/usr/bin/open";
    #[cfg(windows)]
    let opener = "explorer.exe";
    #[cfg(not(any(target_os = "macos", windows)))]
    let opener = "xdg-open";
    std::process::Command::new(opener)
        .arg(path)
        .status()
        .map_err(|_| "Could not open the audio folder.")?;
    Ok(())
}

#[tauri::command]
pub async fn mcp_action(window: WebviewWindow, action: Action, port: Option<u16>) -> Result<()> {
    if window.label() != "main" {
        return Err("Open MCP settings in the main window.".into());
    }
    let app = window.app_handle();
    // Keep vault operations off the UI thread and serialize connection changes.
    static SETTINGS: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
    let _guard = SETTINGS.lock().await;
    match action {
        Action::Enable => {
            let port = port
                .filter(|p| *p >= 1024)
                .ok_or("Use a port from 1024 to 65535.")?;
            let digest = tokio::task::spawn_blocking(prepare_token)
                .await
                .map_err(|e| e.to_string())??;
            local(
                app,
                "/agents/enable",
                Some(json!({"port":port, "digest":digest})),
            )
            .await?;
        }
        Action::Disable => {
            local(app, "/agents/disable", Some(json!({}))).await?;
            // Revocation has already removed the verifier, even if the vault is locked.
            let _ = tokio::task::spawn_blocking(|| vault().map(|entry| entry.delete_credential()))
                .await;
        }
        _ => {
            tokio::task::spawn_blocking(move || match action {
                Action::OpenFolder => open_folder(),
                _ => copy(action),
            })
            .await
            .map_err(|e| e.to_string())??;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn credentials_are_bound_to_the_saved_token_and_loopback_port() {
        let conn = Connection {
            port: 17843,
            digest: fingerprint("example"),
        };
        assert!(conn.credentials("stale".into(), false).is_err());
        let encoded = conn.credentials("example".into(), true).unwrap();
        let config: serde_json::Value = serde_json::from_str(&encoded).unwrap();
        let server = &config["mcpServers"]["tts-studio"];
        assert_eq!(server["url"], "http://127.0.0.1:17843/mcp");
        assert_eq!(server["headers"]["Authorization"], "Bearer example");
        assert!(!encoded.contains(&conn.digest));
    }
}
