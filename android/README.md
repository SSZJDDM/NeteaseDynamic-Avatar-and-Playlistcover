# 网易云动态头像 & 歌单封面 · 安卓版

把原 Tauri(Rust) 桌面程序移植到 Android，功能保持一致：扫码登录、GIF/动图转动画 WebP、上传为头像或歌单封面、回读校验帧数。

## 安装

`网易云动态头像-安卓版.apk`（debug 签名，约 81 KB，minSdk 24 / targetSdk 34）。

1. 传到手机后点击安装，若提示"未知来源"需在系统设置里允许该来源安装。
2. 首次打开会弹出使用说明，确认后进入主界面。

## 使用

1. **扫码登录**：用网易云音乐 App 扫码，手机上点确认（日志会显示 801 等待 / 802 待确认 / 803 成功 / 800 过期）。扫不上时点"在官网窗口登录"，在内嵌窗口里用网页登录，成功后自动同步。
2. **选择动图**：点"选择动图"，选 GIF / 动画 WebP / APNG / PNG / JPEG；会显示尺寸、帧数、大小与预览。
3. **转换**：设最长边（240 是头像规格）、画质、"补边成方形"，点"转换为 WebP"；超过 5 MB 会自动降画质重试。也可以"另存为"存到手机。
4. **上传**：选"头像"或"歌单封面"；歌单封面要先在"我的歌单"里选一张，或粘贴歌单链接/ID 点"识别"。上传后程序会回读线上图片数 ANMF 帧，帧数 > 1 才判定成功。

## 与桌面版的差异（实现层面）

原程序用 Rust + Tauri + 无头 Chromium。安卓版不引入 Rust/NDK/Gradle，改用 Java + WebView：

| 能力 | 桌面版 | 安卓版 |
| --- | --- | --- |
| 界面 | Tauri WebView | 同一个 `ui/` 页面，加载自 `file:///android_asset/ui/` |
| 命令桥 | `__TAURI__.core.invoke` | `bridge.js` 提供同名 shim，转发到 `Android.invoke` |
| 登录与取二维码 | 无头 Chromium + CDP | 隐藏 WebView 打开 music.163.com，注入 JS 点登录、截 canvas |
| checkToken | CDP 执行 `WM.getToken` | `loginView.evaluateJavascript` 注入同一段 JS |
| HTTP | reqwest（手动带 cookie） | `HttpURLConnection` + `CookieManager` 镜像 cookie |
| GIF→WebP | `webp_animation` crate | 页面内 `ImageDecoder` 逐帧解码 → canvas `toDataURL('image/webp')` → JS 手写 RIFF/VP8X/ANIM/ANMF 容器 |
| 回读校验 | 解析 RIFF count ANMF | 同样逻辑（Java `countWebpFrames`） |

## 构建

```bash
bash build_apk.sh
```

脚本用 aapt2 → javac(1.8) → d8 → zip → zipalign → apksigner，产物在 `build/NeteaseAvatar.apk`。
需要 JDK 8+ 与一份 build-tools（脚本里 `BT` 指向解压出的 build-tools 目录，`LIB` 指向含 `android.jar` 的目录）。

## 已知限制

- 动图解码依赖系统 WebView 的 `ImageDecoder`（Chromium 94+）。老设备会提示升级 Android System WebView。
- 逐帧编码在手机上比桌面慢，160 帧的 GIF 大约需要十几秒。
- 音视频、通知等无关模块一律未引入；APK 仅 81 KB。
- 与网易云音乐官方无关，仅用于自己的账号或已授权账号。
