use crate::Result;
use enigo::{Direction, Enigo, Key, Keyboard, Settings};
use std::{thread, time::Duration};

#[cfg(target_os = "macos")]
mod platform {
    use super::*;
    use objc2::{rc::Retained, runtime::ProtocolObject};
    use objc2_app_kit::{NSPasteboard, NSPasteboardItem, NSPasteboardWriting};
    use objc2_foundation::NSArray;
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
#[cfg(any(target_os = "macos", windows))]
pub fn selection(app: &tauri::AppHandle) -> Result<String> {
    let mut keyboard = Enigo::new(&Settings::default()).map_err(|e| e.to_string())?;
    let mut clipboard = arboard::Clipboard::new().map_err(|e| e.to_string())?;
    let backup = platform::Backup::take(app)?;
    let before = platform::sequence();
    let modifier = if cfg!(target_os = "macos") {
        Key::Meta
    } else {
        Key::Control
    };
    keyboard
        .key(modifier, Direction::Press)
        .map_err(|e| e.to_string())?;
    let key = if cfg!(windows) {
        Key::Other(0x43)
    } else {
        Key::Unicode('c')
    };
    let sent = keyboard.key(key, Direction::Click);
    let released = keyboard.key(modifier, Direction::Release);
    thread::sleep(Duration::from_millis(80));
    for _ in 0..12 {
        if platform::sequence() != before {
            break;
        }
        thread::sleep(Duration::from_millis(15))
    }
    if platform::sequence() == before {
        return Err("No selection copied. Select text and check Accessibility permissions.".into());
    }
    let changed = platform::sequence();
    let text = clipboard.get_text();
    drop(clipboard);
    if platform::sequence() == changed {
        backup.restore()?;
    }
    sent.and(released).map_err(|e| e.to_string())?;
    text.map_err(|_| "Select some text first".into())
}
#[cfg(not(any(target_os = "macos", windows)))]
pub fn selection(_app: &tauri::AppHandle) -> Result<String> {
    Err("Selection capture requires macOS or Windows".into())
}
