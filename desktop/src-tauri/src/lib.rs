use serde::Serialize;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};
use tauri::{Manager, RunEvent, State};

#[derive(Serialize, Clone)]
pub struct BackendInfo {
    pub base_url: String,
    pub token: String,
}

struct BackendState {
    info: BackendInfo,
    child: Mutex<Option<Child>>,
}

fn find_free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .unwrap_or(8765)
}

fn generate_ephemeral_token() -> String {
    let mut bytes = [0u8; 32];
    if getrandom::getrandom(&mut bytes).is_err() {
        // Should never fail on modern OS CSPRNG
        return format!("{:x}", std::time::SystemTime::now().elapsed().unwrap_or_default().as_nanos());
    }
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

fn wait_for_health(port: u16, timeout: Duration) -> bool {
    let start = Instant::now();
    let addr = format!("127.0.0.1:{}", port);
    while start.elapsed() < timeout {
        if let Ok(mut stream) = TcpStream::connect(&addr) {
            let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
            let req = format!(
                "GET /api/v1/health HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nConnection: close\r\n\r\n",
                port
            );
            if stream.write_all(req.as_bytes()).is_ok() {
                let mut buf = String::new();
                if stream.read_to_string(&mut buf).is_ok() && buf.contains("200 OK") {
                    return true;
                }
            }
        }
        thread::sleep(Duration::from_millis(200));
    }
    false
}

fn spawn_backend(port: u16, token: &str) -> Option<Child> {
    // 1. Prefer bundled PyInstaller sidecar executable beside the desktop binary
    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(dir) = exe_path.parent() {
            let sidecar_name = if cfg!(windows) {
                "gstrecon-backend.exe"
            } else {
                "gstrecon-backend"
            };
            let sidecar = dir.join(sidecar_name);
            if sidecar.exists() {
                return Command::new(sidecar)
                    .env("GSTRECON_HOST", "127.0.0.1")
                    .env("GSTRECON_PORT", port.to_string())
                    .env("GSTRECON_AUTH_TOKEN", token)
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .spawn()
                    .ok();
            }
        }
    }

    // 2. Development fallback: spawn local Python FastAPI server
    let py_cmd = if cfg!(windows) { "python" } else { "python3" };
    Command::new(py_cmd)
        .args(["-m", "app.main"])
        .current_dir("../../backend")
        .env("GSTRECON_HOST", "127.0.0.1")
        .env("GSTRECON_PORT", port.to_string())
        .env("GSTRECON_AUTH_TOKEN", token)
        .spawn()
        .ok()
}

#[tauri::command]
fn get_backend_info(state: State<'_, BackendState>) -> BackendInfo {
    state.info.clone()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let port = find_free_port();
    let token = generate_ephemeral_token();
    let child = spawn_backend(port, &token);
    let _ready = wait_for_health(port, Duration::from_secs(12));

    let state = BackendState {
        info: BackendInfo {
            base_url: format!("http://127.0.0.1:{}/api/v1", port),
            token,
        },
        child: Mutex::new(child),
    };

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_shell::init())
        .manage(state)
        .invoke_handler(tauri::generate_handler![get_backend_info])
        .build(tauri::generate_context!())
        .expect("error while building GSTRecon desktop application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            let state = app_handle.state::<BackendState>();
            if let Ok(mut guard) = state.child.lock() {
                if let Some(mut proc_child) = guard.take() {
                    let _ = proc_child.kill();
                    let _ = proc_child.wait();
                }
            };
        }
    });
}
