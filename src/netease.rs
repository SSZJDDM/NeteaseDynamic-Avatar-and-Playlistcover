use std::{
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

use anyhow::{Context, Result, bail};
use base64::{Engine, engine::general_purpose::STANDARD};
use reqwest::{
    Url,
    blocking::{Client, RequestBuilder},
    header::{CONTENT_TYPE, COOKIE},
    redirect::Policy,
};
use serde::Serialize;
use serde_json::Value;

use crate::{
    browser::{Browser, HOME},
    media,
};

const USER_AGENT: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0";

#[derive(Clone, Serialize)]
pub struct Account {
    uid: String,
    nickname: String,
    avatar: String,
}

#[derive(Serialize)]
pub struct LoginPoll {
    code: u16,
    account: Option<Account>,
}

#[derive(Serialize)]
pub struct Playlist {
    id: String,
    name: String,
    count: u64,
    creator: String,
    cover: Option<String>,
}

#[derive(Serialize)]
pub struct Upload {
    ok: bool,
    frames: usize,
    logs: Vec<String>,
}

pub struct Session {
    browser: Option<Browser>,
    cookies: Vec<Value>,
    account: Option<Account>,
    confirmed_at: Option<Instant>,
    client: Client,
}

impl Session {
    pub fn new() -> Result<Self> {
        let client = Client::builder()
            .timeout(Duration::from_secs(16))
            .user_agent(USER_AGENT)
            .redirect(Policy::custom(|attempt| {
                if attempt.previous().len() >= 4 {
                    return attempt.error("网易云重定向次数过多");
                }
                if attempt.url().scheme() != "https"
                    || attempt
                        .previous()
                        .first()
                        .is_none_or(|origin| origin.host_str() != attempt.url().host_str())
                {
                    return attempt.stop();
                }
                attempt.follow()
            }))
            .build()?;
        Ok(Self {
            client,
            browser: None,
            cookies: Vec::new(),
            account: None,
            confirmed_at: None,
        })
    }

    pub fn new_qr(&mut self, visible: bool) -> Result<Option<String>> {
        if self.account.is_some() {
            self.logout();
        }
        self.cookies.clear();
        self.confirmed_at = None;
        self.browser = None;
        let mut browser = Browser::open(visible)?;
        let deadline = Instant::now() + Duration::from_secs(24);
        while Instant::now() < deadline {
            if !browser.is_running() {
                bail!("浏览器窗口已关闭");
            }
            if let Some(qr) = browser.qr_image()? {
                self.browser = Some(browser);
                return Ok((!visible).then_some(qr));
            }
            browser.open_login()?;
            thread::sleep(Duration::from_millis(550));
        }
        if visible {
            self.browser = Some(browser);
            return Ok(None);
        }
        bail!("网易云官网未生成二维码，可以在官网窗口登录");
    }

    pub fn poll(&mut self) -> Result<LoginPoll> {
        if let Some(account) = &self.account {
            return Ok(LoginPoll {
                code: 803,
                account: Some(account.clone()),
            });
        }
        let browser = self.browser.as_mut().context("请先生成二维码")?;
        if !browser.is_running() {
            self.browser = None;
            bail!("登录窗口已关闭，请刷新二维码");
        }
        self.cookies = browser.cookies()?;
        if self.cookie("MUSIC_U").is_none() {
            let code = self.browser.as_mut().unwrap().qr_status()?;
            return Ok(LoginPoll {
                code,
                account: None,
            });
        }
        let confirmed_at = *self.confirmed_at.get_or_insert_with(Instant::now);
        let account = match self.fetch_account() {
            Ok(Some(account)) => account,
            _ if confirmed_at.elapsed() < Duration::from_secs(22) => {
                return Ok(LoginPoll {
                    code: 806,
                    account: None,
                });
            }
            Ok(None) => bail!("手机授权已收到，但网易云未返回账号。请刷新二维码或使用官网窗口登录"),
            Err(error) => return Err(error.context("已收到手机授权，读取账号失败")),
        };
        self.account = Some(account.clone());
        if self.browser.as_ref().is_some_and(|browser| browser.visible) {
            self.browser = None;
        }
        Ok(LoginPoll {
            code: 803,
            account: Some(account),
        })
    }

    pub fn logout(&mut self) {
        if self.cookie("MUSIC_U").is_some() {
            let request = self
                .api_request("/api/logout", true)
                .timeout(Duration::from_secs(5));
            let _ = request.send();
        }
        self.account = None;
        self.cookies.clear();
        self.confirmed_at = None;
        self.browser = None;
    }

    pub fn playlists(&self) -> Result<Vec<Playlist>> {
        let account = self.account.as_ref().context("请先登录网易云")?;
        let request = self.api_request("/api/user/playlist", false).query(&[
            ("uid", account.uid.as_str()),
            ("limit", "1000"),
            ("offset", "0"),
        ]);
        let data = read_json(request)?;
        let items = data["playlist"]
            .as_array()
            .with_context(|| api_error("获取歌单失败", &data))?;
        Ok(items
            .iter()
            .filter(|item| id(&item["creator"]["userId"]).as_deref() == Some(&account.uid))
            .filter_map(playlist)
            .collect())
    }

    pub fn playlist_detail(&self, id: &str) -> Result<Playlist> {
        let data = self.playlist_data(id)?;
        let mut playlist = playlist(&data["playlist"]).context("未找到该歌单，请检查链接或 ID")?;
        let cover = data["playlist"]["coverImgUrl"].as_str().unwrap_or_default();
        playlist.cover = self.fetch_cover(cover).ok();
        Ok(playlist)
    }

    pub fn upload(
        &mut self,
        raw: Vec<u8>,
        target: &str,
        playlist_id: Option<&str>,
    ) -> Result<Upload> {
        self.account.as_ref().context("请先登录网易云")?;
        let frames = media::count_webp_frames(&raw);
        if frames < 2 || raw.len() > media::UPLOAD_LIMIT {
            bail!("请选择不超过 5 MB 的动画 WebP");
        }
        let playlist_id = match target {
            "avatar" => None,
            "playlist" => Some(
                playlist_id
                    .filter(|id| valid_id(id))
                    .context("请先选择有效的歌单")?,
            ),
            _ => bail!("无效的上传位置"),
        };
        let mut logs = vec![format!(
            "上传 {:.1} KiB，{frames} 帧",
            raw.len() as f32 / 1024.0
        )];
        let data = self.post(
            "/api/nos/token/alloc",
            &[
                ("filename", "upload.jpg"),
                ("ext", "jpg"),
                (
                    "type",
                    if playlist_id.is_none() {
                        "image"
                    } else {
                        "other"
                    },
                ),
                ("bucket", "yyimgs"),
                ("local", "false"),
                ("nos_product", "0"),
                ("return_body", r#"{"code":200,"size":"$(ObjectSize)"}"#),
            ],
        )?;
        require_ok("取上传凭证失败", &data)?;
        let alloc = &data["result"];
        let bucket = alloc["bucket"].as_str().context("上传响应缺少存储桶")?;
        let object_key = alloc["objectKey"]
            .as_str()
            .context("上传响应缺少对象路径")?;
        let token = alloc["token"].as_str().context("上传响应缺少凭证")?;
        let doc_id = id(&alloc["docId"])
            .or_else(|| object_key.rsplit('/').next().map(str::to_owned))
            .filter(|id| !id.is_empty())
            .context("上传响应缺少图片 ID")?;
        let host = self.upload_host(bucket);
        let mut uri = trusted_https(&host, &["127.net", "126.net", "163.com"])?;
        uri.path_segments_mut()
            .map_err(|_| anyhow::anyhow!("无效的上传地址"))?
            .pop_if_empty()
            .push(bucket)
            .extend(object_key.split('/'));
        if uri.path().contains("/../") {
            bail!("上传对象路径无效");
        }
        let response = self
            .client
            .post(uri)
            .query(&[("offset", "0"), ("complete", "true"), ("version", "1.0")])
            .header("x-nos-token", token)
            .header(CONTENT_TYPE, "image/webp")
            .body(raw)
            .timeout(Duration::from_secs(60))
            .send()
            .context("NOS 上传失败")?;
        if !response.status().is_success() {
            bail!("NOS 上传失败（HTTP {}）", response.status());
        }
        logs.push("NOS 原始动图上传成功".to_owned());

        let check_token = self.check_token();
        if check_token.is_empty() {
            logs.push("官网未返回 checkToken".to_owned());
        }
        let url = if let Some(playlist_id) = playlist_id {
            self.set_playlist_cover(playlist_id, &doc_id, &check_token, &mut logs)?;
            self.playlist_data(playlist_id)?["playlist"]["coverImgUrl"]
                .as_str()
                .unwrap_or_default()
                .to_owned()
        } else {
            let mut form = vec![("imgid", doc_id.as_str())];
            if !check_token.is_empty() {
                form.push(("checkToken", &check_token));
            }
            let response = self.post("/api/user/avatar/upload/v1", &form)?;
            require_ok("头像更新失败", &response)?;
            match response["url"].as_str().filter(|url| !url.is_empty()) {
                Some(url) => url.to_owned(),
                None => self
                    .fetch_account()?
                    .map(|account| account.avatar)
                    .unwrap_or_default(),
            }
        };
        let result = self.verify_image(&url);
        let frames = match result {
            Ok(frames) => {
                logs.push(format!("线上回读：{frames} 个 WebP 动画帧"));
                frames
            }
            Err(error) => {
                logs.push(format!("设置接口已成功，线上回读失败：{error}"));
                0
            }
        };
        Ok(Upload {
            ok: frames > 1,
            frames,
            logs,
        })
    }

    fn set_playlist_cover(
        &self,
        id: &str,
        image: &str,
        token: &str,
        logs: &mut Vec<String>,
    ) -> Result<()> {
        let base = [("id", id), ("coverImgId", image)];
        let csrf = self.cookie("__csrf");
        let mut forms = Vec::new();
        if !token.is_empty() {
            forms.push([base.as_slice(), &[("checkToken", token)]].concat());
        }
        if let Some(csrf) = &csrf {
            forms.push([base.as_slice(), &[("csrf_token", csrf)]].concat());
        }
        forms.push(base.to_vec());
        if !token.is_empty() {
            forms.push(vec![("id", id), ("imgId", image), ("checkToken", token)]);
        }
        let mut response = Value::Null;
        for form in forms {
            response = self.post("/api/playlist/cover/update", &form)?;
            let code = &response["code"];
            logs.push(format!("歌单封面接口返回 {code}"));
            if code == 200 {
                return Ok(());
            }
        }
        bail!("{}", api_error("歌单封面更新失败", &response))
    }

    fn check_token(&mut self) -> String {
        if self
            .browser
            .as_mut()
            .is_none_or(|browser| !browser.is_running())
        {
            let launched = Browser::open(false).and_then(|mut browser| {
                browser.set_cookies(&self.cookies)?;
                Ok(browser)
            });
            self.browser = launched.ok();
        }
        self.browser
            .as_mut()
            .and_then(|browser| browser.check_token().ok())
            .unwrap_or_default()
    }

    fn cookie(&self, name: &str) -> Option<String> {
        self.cookies
            .iter()
            .filter(|c| c["name"] == name)
            .filter_map(|c| c["value"].as_str())
            .find(|value| !value.is_empty())
            .map(str::to_owned)
    }

    fn api_request(&self, path: &str, post: bool) -> RequestBuilder {
        let url = format!("{HOME}{path}");
        let request = if post {
            self.client.post(url)
        } else {
            self.client.get(url)
        };
        request
            .header("Origin", HOME)
            .header("Referer", format!("{HOME}/"))
            .header("Accept", "application/json")
            .header(COOKIE, cookie_header(&self.cookies, path))
    }

    fn post(&self, path: &str, form: &[(&str, &str)]) -> Result<Value> {
        read_json(self.api_request(path, true).form(form))
    }

    fn fetch_account(&self) -> Result<Option<Account>> {
        let data = read_json(self.api_request("/api/nuser/account/get", false))?;
        Ok(id(&data["account"]["id"])
            .filter(|id| id != "0")
            .map(|uid| Account {
                uid,
                nickname: data["profile"]["nickname"]
                    .as_str()
                    .unwrap_or_default()
                    .to_owned(),
                avatar: data["profile"]["avatarUrl"]
                    .as_str()
                    .unwrap_or_default()
                    .to_owned(),
            }))
    }

    fn playlist_data(&self, id: &str) -> Result<Value> {
        if !valid_id(id) {
            bail!("歌单 ID 无效");
        }
        let stamp = millis().to_string();
        read_json(
            self.api_request("/api/v6/playlist/detail", false)
                .query(&[("id", id), ("timestamp", &stamp)]),
        )
    }

    fn fetch_cover(&self, url: &str) -> Result<String> {
        let url = cdn_url(url)?;
        let response = self
            .client
            .get(url)
            .query(&[("param", "120y120")])
            .send()?
            .error_for_status()?;
        let content_type = response
            .headers()
            .get(CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            .unwrap_or_default();
        let mime = match content_type {
            "image/webp" => "image/webp",
            "image/png" => "image/png",
            "image/jpeg" => "image/jpeg",
            _ => bail!("封面格式无效"),
        };
        let data = bounded_body(response, 512 * 1024)?;
        Ok(format!("data:{mime};base64,{}", STANDARD.encode(data)))
    }

    fn upload_host(&self, bucket: &str) -> String {
        let request = self
            .client
            .get("https://wanproxy.127.net/lbs")
            .query(&[("version", "1.0"), ("bucketname", bucket)]);
        read_json(request)
            .ok()
            .and_then(|json| json["upload"][0].as_str().map(str::to_owned))
            .filter(|host| trusted_https(host, &["127.net", "126.net", "163.com"]).is_ok())
            .unwrap_or_else(|| "https://nosup-hz1.127.net".to_owned())
    }

    fn verify_image(&self, url: &str) -> Result<usize> {
        let url = cdn_url(url)?;
        let response = self
            .client
            .get(url)
            .query(&[("t", millis())])
            .send()?
            .error_for_status()?;
        let data = bounded_body(response, 12 * 1024 * 1024)?;
        Ok(media::count_webp_frames(&data))
    }
}

fn bounded_body(mut response: reqwest::blocking::Response, max: u64) -> Result<Vec<u8>> {
    use std::io::Read;
    let mut bytes = Vec::new();
    (&mut response).take(max + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > max {
        bail!("图片超过读取上限");
    }
    Ok(bytes)
}

fn trusted_https(value: &str, domains: &[&str]) -> Result<Url> {
    let value = value
        .strip_prefix("http://")
        .or_else(|| value.strip_prefix("https://"))
        .unwrap_or(value);
    let url = Url::parse(&format!("https://{value}")).context("图片服务地址无效")?;
    let allowed = url.host_str().is_some_and(|host| {
        domains.iter().any(|domain| {
            host == *domain
                || host
                    .strip_suffix(domain)
                    .is_some_and(|prefix| prefix.ends_with('.'))
        })
    });
    if !allowed || !url.username().is_empty() || url.password().is_some() || url.port().is_some() {
        bail!("图片服务地址不属于网易云");
    }
    Ok(url)
}

fn cdn_url(url: &str) -> Result<Url> {
    trusted_https(url, &["126.net", "127.net", "163.com", "netease.com"])
}

fn cookie_header(cookies: &[Value], path: &str) -> String {
    let mut matching: Vec<_> = cookies
        .iter()
        .filter_map(|cookie| {
            let domain = cookie["domain"].as_str()?;
            if !matches!(domain, ".163.com" | ".music.163.com" | "music.163.com") {
                return None;
            }
            let scope = cookie["path"].as_str().unwrap_or("/");
            let path_matches = path == scope
                || path
                    .strip_prefix(scope)
                    .is_some_and(|rest| scope.ends_with('/') || rest.starts_with('/'));
            if !path_matches {
                return None;
            }
            Some((
                scope.len(),
                cookie["name"].as_str()?,
                cookie["value"].as_str()?,
            ))
        })
        .collect();
    matching.sort_by_key(|cookie| std::cmp::Reverse(cookie.0));
    matching
        .iter()
        .map(|(_, name, value)| format!("{name}={value}"))
        .collect::<Vec<_>>()
        .join("; ")
}

fn millis() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn read_json(request: RequestBuilder) -> Result<Value> {
    let response = request
        .send()
        .context("连接网易云失败")?
        .error_for_status()?;
    let data = bounded_body(response, 12 * 1024 * 1024)?;
    serde_json::from_slice(&data).context("网易云返回的数据格式无效")
}

fn api_error(operation: &str, response: &Value) -> String {
    let message = response["message"]
        .as_str()
        .or_else(|| response["msg"].as_str())
        .unwrap_or_default();
    format!("{operation}（{}） {message}", response["code"])
}

fn require_ok(operation: &str, response: &Value) -> Result<()> {
    if response["code"] != 200 {
        bail!("{}", api_error(operation, response));
    }
    Ok(())
}

fn id(value: &Value) -> Option<String> {
    value
        .as_str()
        .map(str::to_owned)
        .or_else(|| value.as_u64().map(|id| id.to_string()))
}

fn valid_id(id: &str) -> bool {
    !id.is_empty() && id.len() <= 20 && id.bytes().all(|value| value.is_ascii_digit())
}

fn playlist(item: &Value) -> Option<Playlist> {
    Some(Playlist {
        id: id(&item["id"])?,
        name: item["name"].as_str().unwrap_or("未命名歌单").to_owned(),
        count: item["trackCount"].as_u64().unwrap_or(0),
        creator: item["creator"]["nickname"]
            .as_str()
            .unwrap_or_default()
            .to_owned(),
        cover: None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn only_matching_cookie_paths_and_domains_are_forwarded() {
        let cookies = [
            json!({"domain": ".163.com", "name": "MUSIC_U", "value": "test", "path": "/"}),
            json!({"domain": "music.163.com", "name": "__csrf", "value": "short", "path": "/api"}),
            json!({"domain": ".163.com.example.net", "name": "exclude", "value": "other", "path": "/"}),
            json!({"domain": ".163.com", "name": "exclude", "value": "other", "path": "/ap"}),
        ];
        assert_eq!(
            cookie_header(&cookies, "/api/user/playlist"),
            "__csrf=short; MUSIC_U=test"
        );
    }

    #[test]
    fn accepts_netease_cdn_urls_with_https() {
        assert_eq!(
            cdn_url("http://p1.music.126.net/image.webp")
                .unwrap()
                .scheme(),
            "https"
        );
        assert!(cdn_url("https://music.126.net.example.org/image.webp").is_err());
        assert!(cdn_url("https://abc@music.163.com/image.webp").is_err());
    }
}
