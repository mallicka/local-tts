use crate::{root, Result, Studio};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::{self, Cursor},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
    thread,
    time::Duration,
};
use tauri::{AppHandle, Emitter, Manager};
use uuid::Uuid;

#[derive(Clone)]
pub struct Connection {
    pub url: String,
    pub token: String,
}
#[derive(Default)]
pub struct Sidecar {
    pub connection: Mutex<Option<Connection>>,
    pub progress: Mutex<Value>,
    busy: AtomicBool,
    exiting: AtomicBool,
    child: Mutex<Option<Tree>>,
}
impl Sidecar {
    pub fn get(&self) -> Result<Connection> {
        self.connection
            .lock()
            .unwrap()
            .clone()
            .ok_or("Local engine is not ready yet".into())
    }
    pub fn shutdown(&self) {
        self.exiting.store(true, Ordering::SeqCst);
        self.child.lock().unwrap().take();
        // The managed process may be force-terminated before its lifespan cleanup.
        let _ = fs::remove_file(root().join("cli-session.json"));
    }
}
fn progress(app: &AppHandle, phase: &str, message: &str) {
    let value = json!({"phase":phase,"message":message});
    *app.state::<Studio>().side.progress.lock().unwrap() = value.clone();
    let _ = app.emit("setup-progress", value);
}

struct Tree {
    process: Child,
    #[cfg(windows)]
    job: isize,
}
impl Tree {
    fn start(cmd: &mut Command) -> Result<Self> {
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            cmd.process_group(0);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        #[allow(unused_mut)]
        let mut process = cmd
            .stdin(Stdio::null())
            .spawn()
            .map_err(|e| e.to_string())?;
        #[cfg(windows)]
        unsafe {
            use std::os::windows::io::AsRawHandle;
            use windows_sys::Win32::{Foundation::CloseHandle, System::JobObjects::*};
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            if job.is_null()
                || SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    &limits as *const _ as _,
                    std::mem::size_of_val(&limits) as u32,
                ) == 0
                || AssignProcessToJobObject(job, process.as_raw_handle()) == 0
            {
                let _ = process.kill();
                CloseHandle(job);
                return Err("Windows could not supervise the engine process".into());
            }
            Ok(Self {
                process,
                job: job as isize,
            })
        }
        #[cfg(unix)]
        Ok(Self { process })
    }
}
impl Drop for Tree {
    fn drop(&mut self) {
        #[cfg(unix)]
        unsafe {
            libc::kill(-(self.process.id() as i32), libc::SIGKILL);
        }
        #[cfg(windows)]
        unsafe {
            windows_sys::Win32::Foundation::CloseHandle(self.job as _);
        }
        let _ = self.process.wait();
    }
}

fn artifact() -> Result<(&'static str, &'static str)> {
    Ok(match (std::env::consts::OS, std::env::consts::ARCH) {
        ("macos", "aarch64") => (
            "uv-aarch64-apple-darwin.tar.gz",
            "66e37d91f839e12481d7b932a1eccbfe732560f42c1cfb89faddfa2454534ba8",
        ),
        ("macos", "x86_64") => (
            "uv-x86_64-apple-darwin.tar.gz",
            "0a4bc8fcde4974ea3560be21772aeecab600a6f43fa6e58169f9fa7b3b71d302",
        ),
        ("windows", "x86_64") => (
            "uv-x86_64-pc-windows-msvc.zip",
            "fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1",
        ),
        ("linux", "x86_64") => (
            "uv-x86_64-unknown-linux-gnu.tar.gz",
            "6681d691eb7f9c00ac6a3af54252f7ab29ae72f0c8f95bdc7f9d1401c23ea868",
        ),
        _ => return Err("Unsupported CPU or operating system".into()),
    })
}
fn bootstrap(path: &Path) -> std::result::Result<(), Box<dyn std::error::Error>> {
    let (name, hash) = artifact()?;
    let bytes = reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(480))
        .build()?
        .get(format!(
            "https://github.com/astral-sh/uv/releases/download/0.11.7/{name}"
        ))
        .send()?
        .error_for_status()?
        .bytes()?;
    if format!("{:x}", Sha256::digest(&bytes)) != hash {
        return Err("uv download checksum failed".into());
    }
    let mut out = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
    if name.ends_with(".zip") {
        let mut zip = zip::ZipArchive::new(Cursor::new(bytes))?;
        io::copy(&mut zip.by_name("uv.exe")?, &mut out)?;
    } else {
        let mut tar = tar::Archive::new(flate2::read::GzDecoder::new(Cursor::new(bytes)));
        for file in tar.entries()? {
            let mut f = file?;
            if f.path()?.file_name() == Some("uv".as_ref()) {
                io::copy(&mut f, &mut out)?;
                break;
            }
        }
    }
    if out.as_file().metadata()?.len() == 0 {
        return Err("Missing uv executable".into());
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        out.as_file()
            .set_permissions(fs::Permissions::from_mode(0o755))?;
    }
    out.persist(path)?;
    Ok(())
}
fn spawn(side: &Sidecar, cmd: &mut Command) -> Result<()> {
    let mut child = side.child.lock().unwrap();
    if side.exiting.load(Ordering::SeqCst) {
        return Err("Exiting".into());
    }
    *child = Some(Tree::start(cmd)?);
    Ok(())
}
fn status(side: &Sidecar) -> Result<Option<std::process::ExitStatus>> {
    side.child
        .lock()
        .unwrap()
        .as_mut()
        .ok_or("Engine was closed")?
        .process
        .try_wait()
        .map_err(|e| e.to_string())
}
fn install(side: &Sidecar, cmd: &mut Command) -> Result<()> {
    let log = fs::OpenOptions::new()
        .append(true)
        .create(true)
        .open(root().join("setup.log"))
        .map_err(|e| e.to_string())?;
    spawn(side, cmd.stderr(log))?;
    loop {
        if let Some(code) = status(side)? {
            side.child.lock().unwrap().take();
            return if code.success() {
                Ok(())
            } else {
                Err("Setup failed. See ~/.tts-studio/setup.log and retry.".into())
            };
        }
        thread::sleep(Duration::from_millis(250))
    }
}
fn resources(app: &AppHandle) -> Result<PathBuf> {
    if cfg!(debug_assertions) {
        Ok(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../sidecar"))
    } else {
        Ok(app
            .path()
            .resource_dir()
            .map_err(|e| e.to_string())?
            .join("sidecar"))
    }
}
fn run(app: &AppHandle) -> Result<()> {
    let state = app.state::<Studio>();
    let side = &state.side;
    let home = root();
    let source = resources(app)?;
    fs::create_dir_all(home.join("bin")).map_err(|e| e.to_string())?;
    let uv = home.join(if cfg!(windows) {
        "bin/uv.exe"
    } else {
        "bin/uv"
    });
    if !uv.exists() {
        progress(app, "setup", "Downloading verified uv runtime");
        bootstrap(&uv).map_err(|e| e.to_string())?;
    }
    let env = home.join(".venv");
    let py = env.join(if cfg!(windows) {
        "Scripts/python.exe"
    } else {
        "bin/python"
    });
    if !py.exists() {
        progress(app, "setup", "Setting up Python 3.11");
        install(
            side,
            Command::new(&uv)
                .args(["venv", "--python", "3.11", "--managed-python"])
                .arg(&env),
        )?;
    }
    let project = source.join("pyproject.toml");
    let stamp = env.join(".studio-ready");
    let apple = cfg!(all(target_os = "macos", target_arch = "aarch64"));
    let version = format!(
        "{}-{:x}",
        apple,
        Sha256::digest(fs::read(&project).map_err(|e| e.to_string())?)
    );
    if fs::read_to_string(&stamp).ok().as_ref() != Some(&version) {
        progress(
            app,
            "setup",
            "Installing speech packages · first launch may take several minutes",
        );
        let mut cmd = Command::new(&uv);
        cmd.args(["pip", "install", "--python"])
            .arg(&py)
            .arg("-r")
            .arg(&project)
            .args(["--extra", if apple { "apple" } else { "cpu" }]);
        if !apple {
            cmd.args(["--torch-backend", "auto"]);
        }
        install(side, &mut cmd)?;
        fs::write(stamp, version).map_err(|e| e.to_string())?;
    }
    progress(app, "setup", "Starting local engine");
    let port = std::net::TcpListener::bind("127.0.0.1:0")
        .and_then(|l| l.local_addr())
        .map_err(|e| e.to_string())?
        .port();
    let conn = Connection {
        url: format!("http://127.0.0.1:{port}"),
        token: Uuid::new_v4().to_string(),
    };
    let mut cmd = Command::new(py);
    cmd.current_dir(&home)
        .env("TTS_TOKEN", &conn.token)
        .env("TTS_HOME", &home)
        .env("TTS_MANAGED", "1")
        .env("TTS_CLI_PORT", port.to_string())
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .args(["-m", "uvicorn", "server:app", "--app-dir"])
        .arg(source)
        .args([
            "--host",
            "127.0.0.1",
            "--port",
            &port.to_string(),
            "--no-access-log",
        ]);
    spawn(side, &mut cmd)?;
    let client = reqwest::blocking::Client::builder()
        .no_proxy()
        .timeout(Duration::from_secs(2))
        .build()
        .map_err(|e| e.to_string())?;
    for _ in 0..240 {
        if status(side)?.is_some() {
            return Err("Local engine exited during startup".into());
        }
        if client
            .get(format!("{}/health", conn.url))
            .bearer_auth(&conn.token)
            .send()
            .is_ok_and(|r| r.status().is_success())
        {
            *side.connection.lock().unwrap() = Some(conn);
            progress(app, "ready", "Engine ready");
            while status(side)?.is_none() {
                thread::sleep(Duration::from_millis(750));
            }
            return Err("Local engine stopped unexpectedly".into());
        }
        thread::sleep(Duration::from_millis(250));
    }
    Err("Local engine did not respond in time".into())
}
#[tauri::command]
pub fn start_engine(app: AppHandle) {
    if app.state::<Studio>().side.busy.swap(true, Ordering::SeqCst) {
        return;
    }
    thread::spawn(move || {
        let state = app.state::<Studio>();
        let error = run(&app).unwrap_err();
        state.side.child.lock().unwrap().take();
        state.side.connection.lock().unwrap().take();
        state.side.busy.store(false, Ordering::SeqCst);
        progress(&app, "error", &error);
    });
}
