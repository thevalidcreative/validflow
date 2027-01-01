//! Runs the Python engine for as long as the app is open.
//!
//! The engine watches its stdin, which we hold open. It closes however the app ends, so
//! the engine always finishes its current file and exits. Nothing has to be killed.

use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Manager};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const BUSY: &str = "Another copy of ValidFlow's engine is already running";

#[derive(Clone, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Status {
    Starting,
    Ready { url: String, token: String },
    Failed { message: String },
}

pub struct Engine {
    token: String,
    status: Mutex<Status>,
    child: Mutex<Option<CommandChild>>,
}

impl Engine {
    pub fn new() -> Self {
        let mut bytes = [0u8; 32];
        getrandom::fill(&mut bytes).expect("the system random source is unavailable");
        Self {
            token: bytes.iter().map(|b| format!("{b:02x}")).collect(),
            status: Mutex::new(Status::Starting),
            child: Mutex::new(None),
        }
    }

    pub fn status(&self) -> Status {
        self.status.lock().unwrap().clone()
    }

    fn set(&self, status: Status) {
        *self.status.lock().unwrap() = status;
    }

    /// Dropping the child closes its stdin, which asks the engine to finish and exit.
    pub fn stop(&self) {
        self.child.lock().unwrap().take();
    }
}

/// Start the engine and restart it if it stops, giving up after quick repeated failures.
pub fn supervise(app: AppHandle) {
    app.state::<Engine>().set(Status::Starting);
    tauri::async_runtime::spawn(async move {
        let mut quick_failures = 0;
        loop {
            let started = Instant::now();
            let message = run_once(&app).await;
            let engine = app.state::<Engine>();
            quick_failures = if started.elapsed() > Duration::from_secs(60) {
                0
            } else {
                quick_failures + 1
            };
            // After a crash the previous engine can need a few seconds to let go.
            let allowed = if message == BUSY { 8 } else { 3 };
            if quick_failures >= allowed {
                engine.set(Status::Failed { message });
                return;
            }
            engine.set(Status::Starting);
            let _ = tauri::async_runtime::spawn_blocking(|| {
                std::thread::sleep(Duration::from_millis(1500))
            })
            .await;
        }
    });
}

/// Run one engine process to its end and say why it ended.
async fn run_once(app: &AppHandle) -> String {
    let engine = app.state::<Engine>();
    let spawned = app
        .shell()
        .sidecar("start")
        .map(|c| {
            c.args(["--exit-with-parent"])
                .env("VALIDFLOW_TOKEN", &engine.token)
        })
        .and_then(|c| c.spawn());
    let (mut events, child) = match spawned {
        Ok(pair) => pair,
        Err(e) => return format!("The engine could not be started: {e}"),
    };
    *engine.child.lock().unwrap() = Some(child);

    let mut reason = String::from("The engine stopped. Details are in the log file");
    while let Some(event) = events.recv().await {
        match event {
            CommandEvent::Stdout(line) => {
                let line = String::from_utf8_lossy(&line);
                let line = line.trim();
                if let Some(port) = line.strip_prefix("VALIDFLOW_PORT=") {
                    engine.set(Status::Ready {
                        url: format!("http://127.0.0.1:{port}"),
                        token: engine.token.clone(),
                    });
                } else if line == "VALIDFLOW_BUSY" {
                    reason = BUSY.into();
                }
            }
            CommandEvent::Error(e) => reason = e,
            CommandEvent::Terminated(_) => break,
            _ => {}
        }
    }
    reason
}
