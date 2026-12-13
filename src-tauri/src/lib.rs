mod audio;
mod clipboard;
mod hotkey;
mod mcp;
mod models;
mod permissions;
mod sidecar;
use std::{
    path::PathBuf,
    sync::{atomic::AtomicBool, Arc, Mutex},
};
use tauri::{
    menu::{MenuBuilder, SubmenuBuilder},
    tray::TrayIconBuilder,
    AppHandle, Emitter, Manager, RunEvent, WindowEvent,
};

pub type Result<T> = std::result::Result<T, String>;
pub fn root() -> PathBuf {
    dirs::home_dir()
        .expect("Home directory unavailable")
        .join(".tts-studio")
}
pub struct Studio {
    config: Mutex<models::Config>,
    side: sidecar::Sidecar,
    client: reqwest::Client,
    cloud: reqwest::Client,
    play: Mutex<Option<Arc<audio::Playback>>>,
    recording: AtomicBool,
    testing_shortcut: AtomicBool,
    shortcut_error: Mutex<Option<String>>,
}
fn reveal(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}
fn report(app: &AppHandle, message: String) {
    reveal(app);
    #[cfg(target_os = "macos")]
    if message == permissions::COPY_DENIED {
        let _ = app.emit_to("main", "copy-denied", ());
        return;
    }
    let _ = app.emit("problem", message);
}
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| reveal(app)))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            mcp::mcp_action,
            models::audio_settings,
            models::snapshot,
            models::model_action,
            models::configure,
            models::recording,
            permissions::permission_status,
            permissions::permission_action,
            hotkey::test_shortcut,
            sidecar::start_engine,
            audio::preview,
            audio::stop
        ])
        .setup(|app| {
            std::fs::create_dir_all(root())?;
            let config = models::Config::read();
            let hotkey = config.active_hotkey().to_owned();
            app.manage(Studio {
                config: Mutex::new(config),
                side: Default::default(),
                client: reqwest::Client::builder().no_proxy().build()?,
                cloud: reqwest::Client::builder()
                    .redirect(reqwest::redirect::Policy::none())
                    .connect_timeout(std::time::Duration::from_secs(15))
                    .read_timeout(std::time::Duration::from_secs(120))
                    .build()?,
                play: Default::default(),
                recording: Default::default(),
                testing_shortcut: Default::default(),
                shortcut_error: Default::default(),
            });
            let mut models = SubmenuBuilder::new(app, "Load downloaded model");
            for m in models::CATALOG.iter() {
                models = models.text(m["id"].as_str().unwrap(), m["name"].as_str().unwrap());
            }
            let menu = MenuBuilder::new(app)
                .text("open", "Open TTS Studio")
                .item(&models.build()?)
                .text("settings", "Shortcuts & Audio")
                .text("permissions", "Settings…")
                .text("stop", "Stop reading")
                .separator()
                .text("quit", "Quit TTS Studio")
                .build()?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .on_menu_event(|app, e| match e.id().as_ref() {
                    "open" => reveal(app),
                    "settings" => {
                        reveal(app);
                        let _ = app.emit("settings", ());
                    }
                    "permissions" => {
                        reveal(app);
                        let _ = app.emit_to("main", "permissions", ());
                    }
                    "stop" => audio::stop(app.clone()),
                    "quit" => app.exit(0),
                    id => {
                        let handle = app.clone();
                        let id = id.to_owned();
                        tauri::async_runtime::spawn(async move {
                            if let Err(e) =
                                models::model_action(handle.clone(), id, "load".into()).await
                            {
                                report(&handle, e)
                            }
                        });
                    }
                })
                .build(app)?;
            if let Err(e) = hotkey::register(app.handle(), "", &hotkey) {
                *app.state::<Studio>().shortcut_error.lock().unwrap() = Some(e);
            }
            hotkey::monitor(app.handle().clone());
            sidecar::start_engine(app.handle().clone());
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .build(tauri::generate_context!())
        .expect("Unable to launch TTS Studio")
        .run(|app, event| match event {
            RunEvent::Exit => {
                audio::stop(app.clone());
                app.state::<Studio>().side.shutdown();
            }
            #[cfg(target_os = "macos")]
            RunEvent::Reopen { .. } => reveal(app),
            _ => {}
        });
}
