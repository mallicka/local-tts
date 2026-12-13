use crate::{audio, Result, Studio};
use std::{sync::atomic::Ordering, thread, time::Duration};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};

fn modifier(key: &str) -> bool {
    matches!(
        key,
        "AltRight" | "ControlRight" | "ShiftRight" | "MetaRight"
    )
}
#[cfg(target_os = "macos")]
fn pressed(key: &str) -> bool {
    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGEventSourceKeyState(state: i32, key: u16) -> bool;
    }
    let code = match key {
        "AltRight" => 61,
        "ControlRight" => 62,
        "ShiftRight" => 60,
        "MetaRight" => 54,
        "Alt" => 58,
        "Control" => 59,
        "Meta" => 55,
        "Shift" => 56,
        _ => return false,
    };
    unsafe { CGEventSourceKeyState(1, code) }
}
#[cfg(windows)]
fn pressed(key: &str) -> bool {
    let code = match key {
        "AltRight" => 165,
        "ControlRight" => 163,
        "ShiftRight" => 161,
        "MetaRight" => 92,
        "Alt" => 164,
        "Control" => 162,
        "Meta" => 91,
        "Shift" => 160,
        _ => return false,
    };
    unsafe { windows_sys::Win32::UI::Input::KeyboardAndMouse::GetAsyncKeyState(code) < 0 }
}
#[cfg(not(any(windows, target_os = "macos")))]
fn pressed(_: &str) -> bool {
    false
}
pub fn wait_release() -> Result<()> {
    for _ in 0..150 {
        if ![
            "Alt",
            "Control",
            "Shift",
            "Meta",
            "AltRight",
            "ControlRight",
            "ShiftRight",
            "MetaRight",
        ]
        .iter()
        .any(|k| pressed(k))
        {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(10))
    }
    Err("Release the shortcut keys to read".into())
}
#[tauri::command]
pub fn test_shortcut(window: tauri::WebviewWindow, enabled: bool) -> Result<()> {
    if window.label() != "main" {
        return Err("Use Settings in the main window.".into());
    }
    let state = window.state::<Studio>();
    if enabled && !state.config.lock().unwrap().selection_enabled {
        return Err("Enable the selection shortcut first.".into());
    }
    state.testing_shortcut.store(enabled, Ordering::Relaxed);
    Ok(())
}

fn trigger(app: &AppHandle) {
    let state = app.state::<Studio>();
    if state.recording.load(Ordering::Relaxed) || !state.config.lock().unwrap().selection_enabled {
        return;
    }
    if state.testing_shortcut.load(Ordering::Relaxed) {
        let _ = app.emit_to("main", "shortcut-detected", ());
        return;
    }
    audio::toggle(app.clone(), None);
}

pub fn register(app: &AppHandle, old: &str, new: &str) -> Result<()> {
    if new == old {
        return Ok(());
    }
    if !new.is_empty() && !modifier(new) {
        if !new.contains('+') && !new.starts_with('F') {
            return Err("Choose a key combination or a right-side modifier".into());
        }
        app.global_shortcut()
            .on_shortcut(new, |app, _, event| {
                if event.state == ShortcutState::Pressed {
                    trigger(app);
                }
            })
            .map_err(|e| format!("Shortcut unavailable. {e}"))?;
    }
    if !old.is_empty() && !modifier(old) {
        if let Err(error) = app.global_shortcut().unregister(old) {
            if !new.is_empty() && !modifier(new) {
                let _ = app.global_shortcut().unregister(new);
            }
            return Err(format!("Could not release the previous shortcut. {error}"));
        }
    }
    Ok(())
}
// Suppress standalone modifier shortcuts when the key is used as part of a chord.
// On macOS the aggregate key-down count avoids observing individual typed keys.
#[cfg(target_os = "macos")]
fn key_count() -> u32 {
    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGEventSourceCounterForEventType(state: i32, ty: u32) -> u32;
    }
    unsafe { CGEventSourceCounterForEventType(1, 10) }
}
#[cfg(not(target_os = "macos"))]
fn key_count() -> u32 {
    0
}
#[cfg(windows)]
fn chord() -> bool {
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::GetAsyncKeyState;
    (0x08..=0xfe)
        .filter(|k| !matches!(k,0x10..=0x12|0x5b|0x5c|0xa0..=0xa5))
        .any(|k| unsafe { GetAsyncKeyState(k) < 0 })
}
#[cfg(not(windows))]
fn chord() -> bool {
    false
}

pub fn monitor(app: AppHandle) {
    thread::spawn(move || {
        let mut tap = None;
        let mut down = false;
        loop {
            let state = app.state::<Studio>();
            let key = state.config.lock().unwrap().active_hotkey().to_owned();
            let held = modifier(&key) && pressed(&key);
            if state.recording.load(Ordering::Relaxed) {
                tap = None;
            } else if held {
                if !down {
                    if state.play.lock().unwrap().is_some()
                        && !state.testing_shortcut.load(Ordering::Relaxed)
                    {
                        audio::stop(app.clone());
                    } else {
                        tap = Some((key.clone(), key_count(), std::time::Instant::now()));
                    }
                }
                if chord() {
                    tap = None;
                }
            } else if let Some((bound, count, at)) = tap.take() {
                if bound == key && count == key_count() && at.elapsed() < Duration::from_millis(800)
                {
                    trigger(&app)
                }
            }
            down = held;
            thread::sleep(Duration::from_millis(if modifier(&key) { 12 } else { 200 }));
        }
    });
}
