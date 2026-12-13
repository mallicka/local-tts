use crate::{hotkey, root, Result, Studio};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    fs,
    io::Write,
    sync::{atomic::Ordering, LazyLock},
};
use tauri::{AppHandle, Emitter, Manager};

#[derive(Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct Provider {
    pub model: String,
    pub voice: String,
    pub url: String,
    pub keyed: bool,
}
#[derive(Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    pub hotkey: String,
    pub selection_enabled: bool,
    pub speed: f32,
    pub reference: String,
    pub mode: String,
    pub voices: HashMap<String, String>,
    pub providers: HashMap<String, Provider>,
}
impl Default for Config {
    fn default() -> Self {
        Self {
            hotkey: if cfg!(target_os = "macos") {
                "AltRight"
            } else {
                "ControlRight"
            }
            .into(),
            selection_enabled: true,
            speed: 1.,
            reference: String::new(),
            mode: "local".into(),
            voices: HashMap::new(),
            providers: HashMap::new(),
        }
    }
}
impl Config {
    pub fn active_hotkey(&self) -> &str {
        if self.selection_enabled {
            &self.hotkey
        } else {
            ""
        }
    }

    pub fn read() -> Self {
        fs::read(root().join("settings.json"))
            .ok()
            .and_then(|s| serde_json::from_slice(&s).ok())
            .unwrap_or_default()
    }
    fn persist(&self) -> Result<()> {
        let mut out = tempfile::NamedTempFile::new_in(root()).map_err(|e| e.to_string())?;
        out.write_all(&serde_json::to_vec(self).map_err(|e| e.to_string())?)
            .map_err(|e| e.to_string())?;
        out.persist(root().join("settings.json"))
            .map_err(|e| e.to_string())?;
        Ok(())
    }
}
pub fn credential(id: &str, p: &Provider) -> Result<keyring::Entry> {
    let account = if id == "custom" {
        format!("custom:{}", p.url)
    } else {
        id.to_string()
    };
    keyring::Entry::new("studio.tts.reader", &account).map_err(|e| e.to_string())
}
pub static CATALOG: LazyLock<Vec<Value>> =
    LazyLock::new(|| serde_json::from_str(include_str!("../../sidecar/catalog.json")).unwrap());
pub fn find(key: &str) -> Result<&'static Value> {
    CATALOG
        .iter()
        .find(|m| m["id"] == key)
        .ok_or("Unknown model".into())
}

pub async fn local(app: &AppHandle, path: &str, data: Option<Value>) -> Result<Value> {
    let state = app.state::<Studio>();
    let c = state.side.get()?;
    let url = format!("{}{path}", c.url);
    let req = match data {
        None => state
            .client
            .get(url)
            .timeout(std::time::Duration::from_secs(4)),
        Some(body) => state.client.post(url).json(&body),
    };
    let res = req
        .bearer_auth(c.token)
        .send()
        .await
        .map_err(|e| e.to_string())?;
    let ok = res.status().is_success();
    let val = res.json::<Value>().await.map_err(|e| e.to_string())?;
    if !ok {
        return Err(val["detail"]
            .as_str()
            .unwrap_or("Engine request failed")
            .to_string());
    }
    Ok(val)
}

#[tauri::command]
pub async fn audio_settings(
    window: tauri::WebviewWindow,
    format: String,
    compression: String,
    ffmpeg: String,
    source: Option<String>,
) -> Result<Value> {
    if window.label() != "main" {
        return Err("Use Audio exports in the main window.".into());
    }
    local(
        window.app_handle(),
        if source.is_some() {
            "/audio/convert"
        } else {
            "/audio/settings"
        },
        Some(json!({"format": format, "compression":compression, "ffmpeg":ffmpeg,"source":source})),
    )
    .await
}

#[tauri::command]
pub async fn snapshot(app: AppHandle) -> Result<Value> {
    let state = app.state::<Studio>();
    let health = if state.side.get().is_ok() {
        local(&app, "/health", None).await?
    } else {
        Value::Null
    };
    Ok(
        json!({"config":state.config.lock().unwrap().clone(),"setup":state.side.progress.lock().unwrap().clone(),"health":health,"apple":cfg!(all(target_os="macos",target_arch="aarch64")),"playing":state.play.lock().unwrap().is_some(),"shortcut_error":state.shortcut_error.lock().unwrap().clone()}),
    )
}
#[tauri::command]
pub async fn model_action(app: AppHandle, id: String, action: String) -> Result<()> {
    let m = find(&id)?;
    let (route, data) = match action.as_str() {
        "load" => {
            let arch = if cfg!(all(target_os = "macos", target_arch = "aarch64"))
                && m.get("mlx").is_some()
            {
                "mlx"
            } else {
                "torch"
            };
            let path = root()
                .join("models")
                .join(m[arch]["repo"].as_str().ok_or("Missing repository")?);
            (
                "/models/load",
                json!({"model_id":id,"adapter":m["adapter"],"local_path":path}),
            )
        }
        "unload" => ("/models/unload", json!({})),
        "download" | "pause" | "cancel" | "delete" => {
            ("/models/manage", json!({"model_id":id,"action":action}))
        }
        _ => return Err("Unknown operation".into()),
    };
    local(&app, route, Some(data)).await?;
    if action == "load" {
        let state = app.state::<Studio>();
        let mut config = state.config.lock().unwrap();
        if config.mode != "local" {
            config.mode = "local".into();
            config.persist()?;
        }
    }
    let _ = app.emit("refresh", ());
    Ok(())
}
#[tauri::command]
pub fn recording(app: AppHandle, enabled: bool) {
    app.state::<Studio>()
        .recording
        .store(enabled, Ordering::Relaxed);
}
#[tauri::command]
pub async fn configure(
    app: AppHandle,
    mut config: Config,
    provider: Option<String>,
    secret: Option<String>,
    forget: Option<bool>,
) -> Result<()> {
    let state = app.state::<Studio>();
    let old = state.config.lock().unwrap().clone();
    if !(0.75..=2.).contains(&config.speed) {
        return Err("Invalid speed".into());
    }
    let edits = std::mem::replace(&mut config.providers, old.providers.clone());
    if let Some(id) = provider {
        if !matches!(id.as_str(), "fish" | "openrouter" | "vercel" | "custom") {
            return Err("Unknown provider".into());
        }
        let mut p = edits.get(&id).ok_or("Missing provider")?.clone();
        if id == "custom" {
            let u = reqwest::Url::parse(&p.url).map_err(|_| "Enter a valid API base URL")?;
            if (u.scheme() != "https"
                && !(u.scheme() == "http"
                    && matches!(u.host_str(), Some("localhost" | "127.0.0.1" | "[::1]"))))
                || !u.username().is_empty()
                || u.password().is_some()
                || u.query().is_some()
                || u.fragment().is_some()
            {
                return Err(
                    "Use HTTPS or loopback HTTP, without credentials or query parameters".into(),
                );
            }
        }
        if p.model.trim().is_empty() {
            return Err("Enter a model ID".into());
        }
        let entry = credential(&id, &p)?;
        p.keyed = old
            .providers
            .get(&id)
            .is_some_and(|before| before.keyed && before.url == p.url);
        if forget == Some(true) {
            match entry.delete_credential() {
                Ok(()) | Err(keyring::Error::NoEntry) => (),
                Err(e) => return Err(e.to_string()),
            }
            p.keyed = false;
            if config.mode == id {
                config.mode = "local".into()
            }
        } else if let Some(key) = secret.filter(|s| !s.trim().is_empty()) {
            entry.set_password(key.trim()).map_err(|e| e.to_string())?;
            p.keyed = true;
        }
        config.providers.insert(id, p);
    }
    if config.mode != "local"
        && !config
            .providers
            .get(&config.mode)
            .is_some_and(|p| p.keyed || config.mode == "custom")
    {
        return Err("Save an API key first".into());
    }
    let failed = state.shortcut_error.lock().unwrap().is_some();
    let previous = if failed { "" } else { old.active_hotkey() };
    let next = config.active_hotkey();
    if config.selection_enabled && next.is_empty() {
        return Err("Record a shortcut before enabling selection reading.".into());
    }
    hotkey::register(&app, previous, next)?;
    if let Err(e) = config.persist() {
        let _ = hotkey::register(&app, next, previous);
        return Err(e);
    }
    *state.shortcut_error.lock().unwrap() = None;
    if !config.selection_enabled {
        state.testing_shortcut.store(false, Ordering::Relaxed);
    }
    *state.config.lock().unwrap() = config;
    let _ = app.emit("refresh", ());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn old_settings_stay_enabled_and_pausing_preserves_binding() {
        let mut c: Config =
            serde_json::from_str(r#"{"hotkey":"Control+Shift+Semicolon"}"#).unwrap();
        assert_eq!(c.active_hotkey(), "Control+Shift+Semicolon");
        c.selection_enabled = false;
        let mut restored: Config =
            serde_json::from_value(serde_json::to_value(&c).unwrap()).unwrap();
        assert_eq!(restored.active_hotkey(), "");
        restored.selection_enabled = true;
        assert_eq!(restored.active_hotkey(), "Control+Shift+Semicolon");
    }
}
