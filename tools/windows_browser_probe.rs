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
    match Command::new(binary).arg("--headless=new").arg(profile_arg)
        .args(filtered(&args[2..])).args(["--dump-dom", "about:blank"]).status() {
        Ok(s) if s.success() => ExitCode::SUCCESS,
        _ => ExitCode::FAILURE,
    }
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
