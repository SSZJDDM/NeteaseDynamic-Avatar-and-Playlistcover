#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod browser;
mod media;
mod netease;

use std::sync::{Arc, Mutex};

use anyhow::{Context, Result};
use rfd::FileDialog;
use tauri::{Manager, State, async_runtime};
use tauri_plugin_opener::OpenerExt;

use media::{Media, MediaInfo};
use netease::{LoginPoll, Playlist, Session, Upload};

const PROJECT_URL: &str = "https://github.com/SSZJDDM/NeteaseDynamic-Avatar-and-Playlistcover";

struct AppState {
    session: Arc<Mutex<Option<Session>>>,
    media: Arc<Mutex<Option<Media>>>,
}

async fn work<T: Send + 'static>(
    job: impl FnOnce() -> Result<T> + Send + 'static,
) -> Result<T, String> {
    async_runtime::spawn_blocking(job)
        .await
        .map_err(|_| "后台操作意外中断".to_owned())?
        .map_err(|error| format!("{error:#}"))
}

async fn with_session<T: Send + 'static>(
    state: &AppState,
    job: impl FnOnce(&mut Session) -> Result<T> + Send + 'static,
) -> Result<T, String> {
    let state = state.session.clone();
    work(move || {
        let mut state = state
            .lock()
            .map_err(|_| anyhow::anyhow!("无法访问网易云会话"))?;
        if state.is_none() {
            *state = Some(Session::new()?);
        }
        job(state.as_mut().unwrap())
    })
    .await
}

#[tauri::command]
async fn start_login(visible: bool, state: State<'_, AppState>) -> Result<Option<String>, String> {
    with_session(&state, move |session| session.new_qr(visible)).await
}

#[tauri::command]
async fn poll_login(state: State<'_, AppState>) -> Result<LoginPoll, String> {
    with_session(&state, Session::poll).await
}

#[tauri::command]
async fn logout(state: State<'_, AppState>) -> Result<(), String> {
    with_session(&state, |session| {
        session.logout();
        Ok(())
    })
    .await
}

#[tauri::command]
async fn playlists(state: State<'_, AppState>) -> Result<Vec<Playlist>, String> {
    with_session(&state, |session| session.playlists()).await
}

#[tauri::command]
async fn playlist_detail(id: String, state: State<'_, AppState>) -> Result<Playlist, String> {
    with_session(&state, move |session| session.playlist_detail(&id)).await
}

#[tauri::command]
async fn choose_image(state: State<'_, AppState>) -> Result<Option<MediaInfo>, String> {
    let media = state.media.clone();
    work(move || {
        let Some(path) = FileDialog::new()
            .set_title("选择动图")
            .add_filter("图片", &["gif", "webp", "png", "apng", "jpg", "jpeg"])
            .pick_file()
        else {
            return Ok(None);
        };
        let (image, info) = Media::open(&path)?;
        *media
            .lock()
            .map_err(|_| anyhow::anyhow!("无法访问所选图片"))? = Some(image);
        Ok(Some(info))
    })
    .await
}

#[tauri::command]
async fn convert_image(
    size: u32,
    quality: u8,
    square: bool,
    state: State<'_, AppState>,
) -> Result<MediaInfo, String> {
    let media = state.media.clone();
    work(move || {
        let mut media = media
            .lock()
            .map_err(|_| anyhow::anyhow!("无法访问所选图片"))?;
        media
            .as_mut()
            .context("请先选择动图")?
            .convert(size, quality, square)
    })
    .await
}

#[tauri::command]
async fn save_image(state: State<'_, AppState>) -> Result<bool, String> {
    let media = state.media.clone();
    work(move || {
        let (name, data) = {
            let media = media
                .lock()
                .map_err(|_| anyhow::anyhow!("无法访问所选图片"))?;
            let (name, data) = media.as_ref().context("请先选择动图")?.webp()?;
            (name.to_owned(), data.to_vec())
        };
        let Some(path) = FileDialog::new()
            .set_title("保存 WebP")
            .set_file_name(name)
            .add_filter("WebP", &["webp"])
            .save_file()
        else {
            return Ok(false);
        };
        media::write_file(&path, &data)?;
        Ok(true)
    })
    .await
}

#[tauri::command]
async fn upload_image(
    target: String,
    playlist_id: Option<String>,
    state: State<'_, AppState>,
) -> Result<Upload, String> {
    let media = state.media.clone();
    with_session(&state, move |session| {
        let data = {
            let media = media
                .lock()
                .map_err(|_| anyhow::anyhow!("无法访问所选图片"))?;
            let (_, bytes) = media.as_ref().context("请先选择动图")?.webp()?;
            bytes.to_vec()
        };
        session.upload(data, &target, playlist_id.as_deref())
    })
    .await
}

#[tauri::command]
async fn open_project_github(app: tauri::AppHandle) -> Result<(), String> {
    app.opener()
        .open_url(PROJECT_URL, None::<&str>)
        .map_err(|error| format!("无法打开 GitHub：{error}"))
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(AppState {
            session: Arc::new(Mutex::new(None)),
            media: Arc::new(Mutex::new(None)),
        })
        .invoke_handler(tauri::generate_handler![
            start_login,
            poll_login,
            logout,
            playlists,
            playlist_detail,
            choose_image,
            convert_image,
            save_image,
            upload_image,
            open_project_github
        ])
        .build(tauri::generate_context!())
        .expect("无法启动网易云动态头像&歌单封面");
    app.run(|handle, event| {
        if matches!(event, tauri::RunEvent::Exit) {
            handle
                .state::<AppState>()
                .session
                .lock()
                .ok()
                .and_then(|mut session| session.take());
        }
    });
}
