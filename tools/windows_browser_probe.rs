// Qualification prototype only. Not a production browser launcher.
use std::{env, ffi::OsString, path::Path, process::{Command, ExitCode}};
fn filtered(args: &[OsString]) -> Vec<OsString> {
    let allowed = ["--no-first-run", "--mute-audio", "--hide-scrollbars",
        "--force-color-profile=srgb", "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
        "--enable-automation", "--disable-gpu"];
    args.iter().filter(|a| allowed.iter().any(|v| a.as_os_str() == std::ffi::OsStr::new(v))).cloned().collect()
}
fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).collect();
    if args.len() < 2 { return ExitCode::FAILURE; }
    let binary = Path::new(&args[0]);
    let profile = Path::new(&args[1]);
    if !binary.is_absolute() || !binary.is_file() || !profile.is_absolute() {
        return ExitCode::FAILURE;
    }
    // Require a fresh directory. Never use an existing browser profile.
    if std::fs::create_dir(profile).is_err() { return ExitCode::FAILURE; }
    let mut profile_arg = OsString::from("--user-data-dir=");
    profile_arg.push(profile);
    let shot = profile.join("probe.png");
    let mut shot_arg = OsString::from("--screenshot=");
    shot_arg.push(&shot);
    let mut child = match Command::new(binary).arg("--headless=new").arg(profile_arg)
        .args(filtered(&args[2..])).arg(shot_arg)
        .args(["--window-size=320,180", "about:blank"]).spawn() {
        Ok(child) => child,
        Err(_) => return ExitCode::FAILURE,
    };
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(30);
    loop {
        match child.try_wait() {
            Ok(Some(s)) if !s.success() => return ExitCode::FAILURE,
            Ok(Some(_)) => break,
            Ok(None) if std::time::Instant::now() < deadline => {},
            _ => { let _ = child.kill(); let _ = child.wait(); return ExitCode::FAILURE; }
        }
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    while std::time::Instant::now() < deadline {
        if let Ok(data) = std::fs::read(&shot) {
            if valid_png(&data) {
                println!("SCREENSHOT PASS: {}", shot.display());
                return ExitCode::SUCCESS;
            }
        }
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    ExitCode::FAILURE
}
fn valid_png(data: &[u8]) -> bool {
    data.len() >= 45 && data.starts_with(b"\x89PNG\r\n\x1a\n")
        && &data[12..16] == b"IHDR"
        && data[16..20] == 320u32.to_be_bytes()
        && data[20..24] == 180u32.to_be_bytes()
        && data.ends_with(b"IEND\xaeB`\x82")
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_unsafe_and_unknown_flags() {
        let args = ["--no-sandbox", "--disable-web-security", "--user-data-dir=other",
            "--remote-debugging-pipe", "--remote-debugging-port=9222", "https://example.com",
            "--mute-audio"].map(OsString::from);
        assert_eq!(filtered(&args), vec![OsString::from("--mute-audio")]);
    }
}
