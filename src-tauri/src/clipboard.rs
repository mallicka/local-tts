use crate::Result;
mod keys;

// Serialize explicit credential copies with selection backup and restore.
pub(crate) static CAPTURE: std::sync::Mutex<()> = std::sync::Mutex::new(());
use enigo::{Enigo, Keyboard, Settings};
use std::{thread, time::Duration};
use tokio_util::sync::CancellationToken;

#[cfg(target_os = "macos")]
mod platform {
    use super::*;
    use objc2::{rc::Retained, runtime::ProtocolObject};
    use objc2_app_kit::{NSPasteboard, NSPasteboardItem, NSPasteboardWriting};
    use objc2_foundation::NSArray;

    pub async fn copy_key(app: &tauri::AppHandle) -> Result<u16> {
        let (tx, rx) = tokio::sync::oneshot::channel();
        app.run_on_main_thread(move || {
            let _ = tx.send(
                crate::permissions::require_copy_access().and_then(|_| keys::resolve_copy_key()),
            );
        })
        .map_err(|e| e.to_string())?;
        rx.await.map_err(|_| "Keyboard layout lookup interrupted")?
    }

    #[test]
    fn off_main_layout_lookup_returns_an_error_instead_of_trapping() {
        let result = thread::spawn(keys::resolve_copy_key).join().unwrap();
        assert!(result.unwrap_err().contains("main thread"));
    }

    pub struct Backup(Vec<Retained<ProtocolObject<dyn NSPasteboardWriting>>>);
    pub fn sequence() -> isize {
        NSPasteboard::generalPasteboard().changeCount()
    }
    impl Backup {
        pub fn take(_app: &tauri::AppHandle) -> Result<Self> {
            let mut items = Vec::new();
            if let Some(old) = NSPasteboard::generalPasteboard().pasteboardItems() {
                for item in old.iter() {
                    let copy = NSPasteboardItem::new();
                    for ty in item.types().iter() {
                        let data = item
                            .dataForType(&ty)
                            .ok_or("Cannot safely preserve this clipboard format")?;
                        if !copy.setData_forType(&data, &ty) {
                            return Err("Cannot back up the clipboard".into());
                        }
                    }
                    items.push(ProtocolObject::from_retained(copy));
                }
            }
            Ok(Self(items))
        }
        pub fn restore(self) -> Result<()> {
            let pb = NSPasteboard::generalPasteboard();
            pb.clearContents();
            if self.0.is_empty() || pb.writeObjects(&NSArray::from_retained_slice(&self.0)) {
                Ok(())
            } else {
                Err("Could not restore clipboard".into())
            }
        }
    }
}
#[cfg(windows)]
mod platform {
    use super::*;
    use std::ptr::null_mut;
    use windows_sys::Win32::System::{DataExchange::*, Memory::*};

    pub async fn copy_key(_: &tauri::AppHandle) -> Result<u16> {
        Ok(0x43) // VK_C
    }
    struct Open;
    impl Open {
        fn new(owner: isize) -> Result<Self> {
            for _ in 0..12 {
                if unsafe { OpenClipboard(owner as _) } != 0 {
                    return Ok(Self);
                }
                thread::sleep(Duration::from_millis(8));
            }
            Err("Clipboard is busy".into())
        }
    }
    impl Drop for Open {
        fn drop(&mut self) {
            unsafe {
                CloseClipboard();
            }
        }
    }
    pub fn sequence() -> u32 {
        unsafe { GetClipboardSequenceNumber() }
    }
    pub struct Backup(Vec<(u32, Vec<u8>)>, isize);
    impl Backup {
        pub fn take(app: &tauri::AppHandle) -> Result<Self> {
            use tauri::Manager;
            let owner = app
                .get_webview_window("main")
                .ok_or("Main window unavailable")?
                .hwnd()
                .map_err(|e| e.to_string())?
                .0 as isize;
            unsafe {
                let _open = Open::new(owner)?;
                let mut out = vec![];
                let mut format = EnumClipboardFormats(0);
                while format != 0 {
                    if !((format == 2 && IsClipboardFormatAvailable(8) != 0)
                        || matches!(format, 1 | 7 | 16) && IsClipboardFormatAvailable(13) != 0)
                    {
                        let ptr = GetClipboardData(format);
                        let n = GlobalSize(ptr);
                        if n == 0 || matches!(format, 2 | 3 | 9 | 14 | 0x80..=0x8e) {
                            return Err("Cannot safely copy this clipboard format".into());
                        }
                        let buf = GlobalLock(ptr);
                        if buf.is_null() {
                            return Err("Could not back up clipboard".into());
                        }
                        out.push((
                            format,
                            std::slice::from_raw_parts(buf as *const u8, n).to_vec(),
                        ));
                        GlobalUnlock(ptr);
                    }
                    format = EnumClipboardFormats(format);
                }
                Ok(Self(out, owner))
            }
        }
        pub fn restore(self) -> Result<()> {
            unsafe {
                let _open = Open::new(self.1)?;
                if EmptyClipboard() == 0 {
                    return Err("Cannot restore clipboard".into());
                }
                for (format, data) in self.0 {
                    let ptr = GlobalAlloc(GMEM_MOVEABLE, data.len());
                    let buf = GlobalLock(ptr);
                    if buf == null_mut() {
                        return Err("Cannot allocate clipboard memory".into());
                    }
                    std::ptr::copy_nonoverlapping(data.as_ptr(), buf as *mut u8, data.len());
                    GlobalUnlock(ptr);
                    if SetClipboardData(format, ptr).is_null() {
                        return Err("Could not restore clipboard".into());
                    }
                }
                Ok(())
            }
        }
    }
}

fn read_copy<T: Eq>(
    before: T,
    mut sequence: impl FnMut() -> T,
    read: impl FnOnce() -> Result<String>,
    restore: impl FnOnce() -> Result<()>,
) -> Result<String> {
    thread::sleep(Duration::from_millis(80));
    for attempt in 0..=12 {
        let changed = sequence();
        if changed != before {
            let text = read();
            if sequence() != changed {
                return Err(
                    "Clipboard changed during capture. Select the text and try again.".into(),
                );
            }
            restore()?;
            return text;
        }
        if attempt != 12 {
            thread::sleep(Duration::from_millis(15));
        }
    }
    Err("No selection copied. Select text and check that Copy works in the source app.".into())
}

#[cfg(any(target_os = "macos", windows))]
pub async fn selection(app: &tauri::AppHandle, cancel: CancellationToken) -> Result<String> {
    let code = platform::copy_key(app).await?;
    let app = app.clone();
    tokio::task::spawn_blocking(move || {
        // Stopping playback drops the async request but cannot abort an in-flight
        // clipboard restore. Never let the next read race that restore.
        let _capture = CAPTURE
            .lock()
            .map_err(|_| "Clipboard capture interrupted")?;
        crate::hotkey::wait_release()?;
        if cancel.is_cancelled() {
            return Err("Cancelled".into());
        }
        let mut keyboard = Enigo::new(&Settings {
            open_prompt_to_get_permissions: false,
            ..Settings::default()
        })
        .map_err(|e| match e {
            #[cfg(target_os = "macos")]
            enigo::NewConError::NoPermission => crate::permissions::COPY_DENIED.to_owned(),
            _ => e.to_string(),
        })?;
        let mut clipboard = arboard::Clipboard::new().map_err(|e| e.to_string())?;
        let before = platform::sequence();
        let backup = platform::Backup::take(&app)?;
        if cancel.is_cancelled() || platform::sequence() != before {
            return Err("Selection capture interrupted. Try again.".into());
        }
        let sent = keys::send_copy(code, |key, direction| {
            keyboard.key(key, direction).map_err(|e| e.to_string())
        });
        let text = read_copy(
            before,
            platform::sequence,
            move || {
                clipboard
                    .get_text()
                    .map_err(|_| "Select some text first".into())
            },
            || backup.restore(),
        );
        sent.and(text)
    })
    .await
    .map_err(|e| e.to_string())?
}
#[cfg(not(any(target_os = "macos", windows)))]
pub async fn selection(_app: &tauri::AppHandle, _cancel: CancellationToken) -> Result<String> {
    Err("Selection capture requires macOS or Windows".into())
}

#[cfg(test)]
mod tests {
    use super::{keys::send_copy, read_copy};
    use enigo::{Direction, Key};
    #[test]
    fn native_copy_releases_modifier_on_click_failure() {
        let (modifier, code) = if cfg!(target_os = "macos") {
            (Key::Meta, 8)
        } else {
            (Key::Control, 0x43)
        };
        for failure in [None, Some(0), Some(1), Some(2)] {
            let mut calls = Vec::new();
            let result = send_copy(code, |key, direction| {
                calls.push((key, direction));
                if failure == Some(calls.len() - 1) {
                    return Err("input denied".into());
                }
                Ok(())
            });
            assert_eq!(result.is_err(), failure.is_some());
            let expected = [
                (modifier, Direction::Press),
                (Key::Other(code.into()), Direction::Click),
                (modifier, Direction::Release),
            ];
            let count = if failure == Some(0) { 1 } else { 3 };
            assert_eq!(calls, expected[..count]);
        }
    }

    #[test]
    fn delayed_copy_preserves_text_and_restores_once() {
        for text in [
            "Main daftar se kaam karta hoon. Aap kya karte hain?",
            "میں دفتر سے کام کرتا ہوں۔ آپ کیا کرتے ہیں؟",
            "English — 日本語\n👩🏽‍💻",
        ] {
            let mut changes = [4, 4, 5, 5].into_iter();
            let mut restored = false;
            let captured = read_copy(
                4,
                || changes.next().unwrap(),
                || Ok(text.into()),
                || {
                    restored = true;
                    Ok(())
                },
            )
            .unwrap();
            assert_eq!(captured, text);
            assert!(restored);
        }
    }

    #[test]
    fn unchanged_clipboard_never_reads_stale_text_or_restores() {
        let result = read_copy(
            5,
            || 5,
            || panic!("stale read"),
            || panic!("unnecessary write"),
        );
        assert!(result.unwrap_err().contains("No selection"));
    }

    #[test]
    fn concurrent_copy_is_not_spoken_or_overwritten() {
        let mut changes = [6, 7].into_iter();
        let result = read_copy(
            5,
            || changes.next().unwrap(),
            || Ok("other copy".into()),
            || panic!("overwrite"),
        );
        assert!(result.unwrap_err().contains("changed"));
    }

    #[test]
    fn non_text_is_restored_and_restore_failure_is_visible() {
        let mut restored = false;
        let result = read_copy(
            1,
            || 2,
            || Err("not text".into()),
            || {
                restored = true;
                Ok(())
            },
        );
        assert_eq!(result.unwrap_err(), "not text");
        assert!(restored);
        let result = read_copy(
            1,
            || 2,
            || Ok("text".into()),
            || Err("restore failed".into()),
        );
        assert_eq!(result.unwrap_err(), "restore failed");
    }
}
