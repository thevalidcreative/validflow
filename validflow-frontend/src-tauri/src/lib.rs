mod engine;

use std::sync::atomic::{AtomicBool, Ordering};

use engine::{Engine, Status};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State, WindowEvent};
use tauri_plugin_dialog::DialogExt;

/// Passed when the app starts at login, so it opens quietly in the tray.
const HIDDEN: &str = "--hidden";

struct Shell {
    keep_in_tray: AtomicBool,
    pause_item: MenuItem<tauri::Wry>,
}

#[tauri::command]
fn engine_status(engine: State<Engine>) -> Status {
    engine.status()
}

#[tauri::command]
fn restart_engine(app: AppHandle, engine: State<Engine>) {
    if matches!(engine.status(), Status::Failed { .. }) {
        engine::supervise(app);
    }
}

#[tauri::command]
fn set_keep_in_tray(shell: State<Shell>, keep: bool) {
    shell.keep_in_tray.store(keep, Ordering::Relaxed);
}

#[tauri::command]
fn set_tray_paused(shell: State<Shell>, paused: bool) -> Result<(), String> {
    let text = if paused {
        "Resume sorting"
    } else {
        "Pause sorting"
    };
    shell.pause_item.set_text(text).map_err(|e| e.to_string())
}

/// The user picks the file here, so the window itself never gets to write files.
#[tauri::command]
async fn save_rules_file(app: AppHandle, contents: String) -> Result<bool, String> {
    let picked = app
        .dialog()
        .file()
        .set_file_name("validflow-rules.json")
        .add_filter("ValidFlow rules", &["json"])
        .blocking_save_file();
    let Some(file) = picked else {
        return Ok(false);
    };
    let path = file.into_path().map_err(|e| e.to_string())?;
    std::fs::write(path, contents).map_err(|e| e.to_string())?;
    Ok(true)
}

fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn build_tray(app: &tauri::App) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Open ValidFlow", true, None::<&str>)?;
    let pause = MenuItem::with_id(app, "pause", "Pause sorting", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    let line = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(app, &[&open, &pause, &line, &quit])?;
    app.manage(Shell {
        keep_in_tray: AtomicBool::new(true),
        pause_item: pause,
    });
    let mut tray = TrayIconBuilder::new()
        .tooltip("ValidFlow")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "open" => show(app),
            "pause" => {
                let _ = app.emit("tray-toggle-pause", ());
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    Ok(())
}

pub fn run() {
    tauri::Builder::default()
        // Must be first: a second launch just brings the running window forward.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            Some(vec![HIDDEN]),
        ))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_shell::init())
        .manage(Engine::new())
        .invoke_handler(tauri::generate_handler![
            engine_status,
            restart_engine,
            set_keep_in_tray,
            set_tray_paused,
            save_rules_file
        ])
        .setup(|app| {
            build_tray(app)?;
            engine::supervise(app.handle().clone());
            if !std::env::args().any(|a| a == HIDDEN) {
                show(app.handle());
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let app = window.app_handle();
                if app.state::<Shell>().keep_in_tray.load(Ordering::Relaxed) {
                    api.prevent_close();
                    let _ = window.hide();
                    let _ = app.emit("hidden-to-tray", ());
                } else {
                    app.exit(0);
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("ValidFlow could not start")
        .run(|app, event| match event {
            tauri::RunEvent::Exit => app.state::<Engine>().stop(),
            #[cfg(target_os = "macos")]
            tauri::RunEvent::Reopen { .. } => show(app),
            _ => {}
        });
}
