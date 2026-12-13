use crate::Result;
use enigo::{Direction, Key};

#[cfg(target_os = "macos")]
// Enigo resolves Unicode keys through HIToolbox. macOS traps (SIGTRAP)
// if that lookup runs on the blocking worker used for clipboard polling.
pub(super) fn resolve_copy_key() -> Result<u16> {
    let _main = objc2::MainThreadMarker::new()
        .ok_or("Keyboard layout lookup requires the macOS main thread")?;
    // Enigo 0.3 returns zero when it can't find the character. Sending
    // that as a keycode could trigger Command+A instead of Copy.
    u16::try_from(Key::Unicode('c'))
        .ok()
        .filter(|code| *code != 0)
        .ok_or_else(|| "Cannot find Copy on this keyboard layout. Try a Latin input source.".into())
}

pub(super) fn send_copy(
    code: u16,
    mut send: impl FnMut(Key, Direction) -> Result<()>,
) -> Result<()> {
    let modifier = if cfg!(target_os = "macos") {
        Key::Meta
    } else {
        Key::Control
    };
    send(modifier, Direction::Press)?;
    // Only native codes cross the thread boundary. Release even if Click fails.
    let sent = send(Key::Other(code.into()), Direction::Click);
    let released = send(modifier, Direction::Release);
    sent.and(released)
}
