use std::{
    env, fs,
    net::{Ipv4Addr, SocketAddr, TcpStream},
    os::windows::process::CommandExt,
    path::PathBuf,
    process::{Child, Command, Stdio},
    thread,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, bail};
use reqwest::{Url, blocking::Client};
use serde_json::{Value, json};
use tempfile::TempDir;
use tungstenite::{Message, WebSocket};

pub const HOME: &str = "https://music.163.com";
const NO_WINDOW: u32 = 0x0800_0000;
const OPEN_LOGIN: &str = include_str!("web/open-login.js");
const QR_IMAGE: &str = include_str!("web/qr-image.js");
const QR_STATUS: &str = include_str!("web/qr-status.js");
const CHECK_TOKEN: &str = include_str!("web/check-token.js");

pub struct Browser {
    process: BrowserProcess,
    control: Cdp,
    page: Cdp,
    pub visible: bool,
}

impl Browser {
    pub fn open(visible: bool) -> Result<Self> {
        let exe = find_browser().context("找不到 Microsoft Edge 或 Google Chrome")?;
        let profile = tempfile::Builder::new().prefix("netease-rust-").tempdir()?;
        let mut command = Command::new(exe);
        command
            .arg("--user-data-dir=".to_owned() + &profile.path().to_string_lossy())
            .args([
                "--remote-debugging-address=127.0.0.1",
                "--remote-debugging-port=0",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                "--disable-extensions",
            ]);
        if visible {
            command.args(["--window-size=1180,820", "--new-window"]);
        } else {
            command.arg("--headless=new").creation_flags(NO_WINDOW);
        }
        let child = command
            .arg("about:blank")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .context("启动浏览器失败")?;
        let mut process = BrowserProcess { child, profile };
        let local = Client::builder()
            .no_proxy()
            .timeout(Duration::from_secs(3))
            .build()?;
        let port_file = process.profile.path().join("DevToolsActivePort");
        let deadline = Instant::now() + Duration::from_secs(15);
        let port = loop {
            if process.child.try_wait()?.is_some() {
                bail!("浏览器窗口已关闭");
            }
            if let Ok(content) = fs::read_to_string(&port_file) {
                if let Some(port) = content
                    .lines()
                    .next()
                    .and_then(|line| line.parse::<u16>().ok())
                {
                    break port;
                }
            }
            if Instant::now() >= deadline {
                bail!("浏览器启动超时");
            }
            thread::sleep(Duration::from_millis(140));
        };
        let version: Value = local
            .get(format!("http://127.0.0.1:{port}/json/version"))
            .send()?
            .json()?;
        let control = Cdp::connect(string(&version, "webSocketDebuggerUrl")?, port)?;
        let tabs: Vec<Value> = local
            .get(format!("http://127.0.0.1:{port}/json/list"))
            .send()?
            .json()?;
        let tab = tabs
            .iter()
            .find(|tab| tab["type"] == "page")
            .context("浏览器未创建登录页面")?;
        let page = Cdp::connect(string(tab, "webSocketDebuggerUrl")?, port)?;
        let mut browser = Self {
            process,
            control,
            page,
            visible,
        };
        browser.restart_page()?;
        Ok(browser)
    }

    pub fn is_running(&mut self) -> bool {
        matches!(self.process.child.try_wait(), Ok(None))
    }

    pub fn restart_page(&mut self) -> Result<()> {
        let navigation = self
            .page
            .call("Page.navigate", json!({"url": format!("{HOME}/")}))?;
        if let Some(error) = navigation["errorText"].as_str() {
            bail!("打开网易云官网失败（{error}）");
        }
        Ok(())
    }

    pub fn open_login(&mut self) -> Result<()> {
        self.page.evaluate(OPEN_LOGIN)?;
        Ok(())
    }

    pub fn qr_image(&mut self) -> Result<Option<String>> {
        let image = self.page.evaluate(QR_IMAGE)?;
        Ok(image
            .as_str()
            .filter(|s| s.starts_with("data:image/png;base64,"))
            .map(str::to_owned))
    }

    pub fn qr_status(&mut self) -> Result<u16> {
        let status = self.page.evaluate(QR_STATUS)?;
        Ok(status
            .as_u64()
            .and_then(|n| u16::try_from(n).ok())
            .unwrap_or(801))
    }

    pub fn cookies(&mut self) -> Result<Vec<Value>> {
        let cookies = self.control.call("Storage.getCookies", json!({}))?;
        let cookies = cookies["cookies"]
            .as_array()
            .context("浏览器未返回 Cookie")?;
        Ok(cookies
            .iter()
            .filter(|cookie| {
                matches!(
                    cookie["domain"]
                        .as_str()
                        .unwrap_or_default()
                        .trim_start_matches('.'),
                    "163.com" | "music.163.com"
                )
            })
            .cloned()
            .collect())
    }

    pub fn set_cookies(&mut self, cookies: &[Value]) -> Result<()> {
        let params: Vec<_> = cookies.iter().map(|cookie| {
            let mut params = json!({
                "name": cookie["name"], "value": cookie["value"], "domain": cookie["domain"],
                "path": cookie["path"], "secure": cookie["secure"], "httpOnly": cookie["httpOnly"],
            });
            if cookie["expires"].as_f64().is_some_and(|expires| expires > 0.0) {
                params["expires"] = cookie["expires"].clone();
            }
            if cookie["sameSite"].is_string() {
                params["sameSite"] = cookie["sameSite"].clone();
            }
            params
        }).collect();
        self.control
            .call("Storage.setCookies", json!({"cookies": params}))?;
        self.restart_page()
    }

    pub fn check_token(&mut self) -> Result<String> {
        let deadline = Instant::now() + Duration::from_secs(8);
        loop {
            if self
                .page
                .evaluate("typeof window.WM?.getToken === 'function'")?
                == true
            {
                return Ok(self
                    .page
                    .evaluate(CHECK_TOKEN)?
                    .as_str()
                    .unwrap_or_default()
                    .to_owned());
            }
            if Instant::now() >= deadline {
                return Ok(String::new());
            }
            thread::sleep(Duration::from_millis(300));
        }
    }
}

struct BrowserProcess {
    child: Child,
    profile: TempDir,
}

impl Drop for BrowserProcess {
    fn drop(&mut self) {
        if matches!(self.child.try_wait(), Ok(None)) {
            let taskkill = env::var_os("SystemRoot")
                .map(PathBuf::from)
                .unwrap_or_else(|| PathBuf::from(r"C:\Windows"))
                .join("System32")
                .join("taskkill.exe");
            let _ = Command::new(taskkill)
                .args(["/F", "/T", "/PID", &self.child.id().to_string()])
                .creation_flags(NO_WINDOW)
                .output();
            let _ = self.child.kill();
            let _ = self.child.wait();
        }
    }
}

struct Cdp {
    socket: WebSocket<TcpStream>,
    next_id: u64,
}

impl Cdp {
    fn connect(address: &str, port: u16) -> Result<Self> {
        let url = Url::parse(address)?;
        if url.scheme() != "ws" || url.host_str() != Some("127.0.0.1") || url.port() != Some(port) {
            bail!("浏览器返回了无效的本地调试地址");
        }
        let addr = SocketAddr::from((Ipv4Addr::LOCALHOST, port));
        let stream = TcpStream::connect_timeout(&addr, Duration::from_secs(4))?;
        stream.set_read_timeout(Some(Duration::from_secs(12)))?;
        stream.set_write_timeout(Some(Duration::from_secs(4)))?;
        let (socket, _) = tungstenite::client(address, stream)?;
        Ok(Self { socket, next_id: 0 })
    }

    fn call(&mut self, method: &str, params: Value) -> Result<Value> {
        self.next_id += 1;
        let id = self.next_id;
        let message = json!({"id": id, "method": method, "params": params});
        self.socket
            .send(Message::Text(message.to_string().into()))?;
        let deadline = Instant::now() + Duration::from_secs(14);
        while Instant::now() < deadline {
            let message = self
                .socket
                .read()
                .with_context(|| format!("浏览器连接错误（{method}）"))?;
            if message.is_close() {
                bail!("浏览器窗口已关闭");
            }
            if let Message::Text(text) = message {
                let response: Value = serde_json::from_str(text.as_str())?;
                if response["id"] == id {
                    if let Some(error) = response["error"]["message"].as_str() {
                        bail!("浏览器操作失败（{method}：{error}）");
                    }
                    return Ok(response["result"].clone());
                }
            }
        }
        bail!("浏览器操作超时（{method}）");
    }

    fn evaluate(&mut self, expression: &str) -> Result<Value> {
        let result = self.call(
            "Runtime.evaluate",
            json!({
                "expression": expression, "awaitPromise": true, "returnByValue": true,
                "userGesture": true
            }),
        )?;
        if result.get("exceptionDetails").is_some() {
            bail!("网易云登录页面脚本运行失败");
        }
        Ok(result["result"]["value"].clone())
    }
}

fn string<'a>(value: &'a Value, key: &str) -> Result<&'a str> {
    value[key]
        .as_str()
        .with_context(|| format!("浏览器响应缺少 {key}"))
}

fn find_browser() -> Option<PathBuf> {
    ["ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"]
        .into_iter()
        .filter_map(env::var_os)
        .flat_map(|root| {
            let root = PathBuf::from(root);
            [
                root.join(r"Microsoft\Edge\Application\msedge.exe"),
                root.join(r"Google\Chrome\Application\chrome.exe"),
            ]
        })
        .find(|path| path.is_file())
}
