// Exercise the real Enigo layout lookup on the process main thread. No
// permission prompt, synthetic input, clipboard access or loaded model needed.
#[cfg(target_os = "macos")]
type Result<T> = std::result::Result<T, String>;
#[cfg(target_os = "macos")]
#[path = "../src/clipboard/keys.rs"]
mod keys;

#[cfg(target_os = "macos")]
fn main() {
    let code =
        keys::resolve_copy_key().expect("Use a keyboard layout with a Latin C for this test");
    assert_ne!(code, 0);
    std::thread::spawn(move || {
        let mut events = Vec::new();
        keys::send_copy(code, |key, direction| {
            // Enigo's actual key conversion. Unicode('c') here would trap on macOS.
            events.push((u16::try_from(key).unwrap(), direction));
            Ok(())
        })
        .unwrap();
        use enigo::Direction::*;
        assert_eq!(events, [(55, Press), (code, Click), (55, Release)]);
    })
    .join()
    .unwrap();
    println!("macOS Copy: resolved on main, translated native keys on worker");
}

#[cfg(not(target_os = "macos"))]
fn main() {}
