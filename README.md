# 网易云动态头像 & 歌单封面

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/SSZJDDM/NeteaseDynamic-Avatar-and-Playlistcover?label=release&color=success)](https://github.com/SSZJDDM/NeteaseDynamic-Avatar-and-Playlistcover/releases)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Android-lightgrey.svg)](#)
[![Desktop: Rust](https://img.shields.io/badge/desktop-Rust%20%2B%20Tauri-orange.svg)](https://www.rust-lang.org/)
[![Android: Java](https://img.shields.io/badge/android-Java%20%2B%20WebView-red.svg)](https://developer.android.com/)

导入动图、预览并转换为动画 WebP，把它设为网易云音乐的**动态头像**或**自建歌单封面**。

支持 Windows 桌面版与 Android 手机版，两边功能一致、界面同源。

| 平台 | 下载 | 要求 |
| --- | --- | --- |
| Windows 10 / 11 x64 | `NeteaseDynamic-Avatar-and-Playlistcover-v1.1.0-Windows-x64.exe`（单文件，8.8 MB） | 系统 WebView2 Runtime，以及 Microsoft Edge 或 Google Chrome |
| Android 7.0+ | `NeteaseDynamic-Avatar-and-Playlistcover-v1.1.0-Android.apk`（81 KB） | minSdk 24 / targetSdk 34；动图解码依赖系统 WebView（Chromium 94+） |

安装包见 [Releases](../../releases)。

本程序免费提供。请留意第三方收费或倒卖。本项目与网易云音乐官方无关，请仅用于你自己的账号或已获明确授权的账号。

## 功能

- **官网扫码登录**。用网易云音乐 App 扫码并在手机上确认。需要进一步验证时，可以打开官网窗口完成（Windows 为内嵌窗口，Android 为内嵌 WebView，登录态自动同步）。
- **动图预览与转换**。支持 GIF、WebP、PNG、APNG 和 JPEG。导入和转换后都可预览动图，支持调整尺寸、画质、透明补边成方形。
- **原样上传动画 WebP**。符合要求的 WebP（≤ 5 MB、帧数 > 1）可直接上传，不重新编码。
- **上传后回读校验**。头像和歌单封面都会回读线上图片并数 ANMF 帧，帧数 > 1 才判定成功。
- **歌单识别**。从自建歌单列表选择，也可以粘贴歌单链接或输入 ID，程序自动识别名称与封面。

## 使用（Windows）

1. 双击程序，首次使用时阅读提示并点击「我知道了」。
2. 用网易云音乐 App 扫描二维码，并在手机上确认登录。
3. 点击「选择动图」。可直接使用小于或等于 5 MB 的动画 WebP，也可先转换、预览或另存。
4. 选择头像或歌单封面后上传。歌单封面建议使用方形图片。
5. 查看日志的线上回读结果。关闭程序会结束本次登录会话，下次打开时重新扫码。

## 使用（Android）

1. 传到手机后点击安装。若提示「未知来源」，需在系统设置里允许该来源安装。
2. **扫码登录**：用网易云音乐 App 扫码，手机上点确认。日志会显示状态码：801 等待扫码 / 802 待确认 / 803 成功 / 800 已过期。扫不上时点「在浏览器窗口扫码登录」。
3. **选择动图**：选 GIF / 动画 WebP / APNG / PNG / JPEG，界面会显示尺寸、帧数、大小与预览。
4. **转换**：设最长边（头像规格 240）、画质、「补边成方形」，点转换；超过 5 MB 会自动降画质重试。「另存为」可存到手机。
5. **上传**：选「头像」或「歌单封面」。歌单封面要先在「我的歌单」里选一张，或粘贴歌单链接／ID 点「识别」。上传后同样会回读线上帧数。

## 两端实现差异

桌面版用 Rust + Tauri + 无头 Chromium；安卓版不引入 Rust／NDK／Gradle，改用 Java + WebView 复刻同一套界面。

| 能力 | 桌面版 | 安卓版 |
| --- | --- | --- |
| 界面 | Tauri WebView | 同一套 `ui/` 页面，加载自 `file:///android_asset/ui/` |
| 命令桥 | `__TAURI__.core.invoke` | `bridge.js` 提供同名 shim，转发到 `Android.invoke` |
| 登录与取二维码 | 无头 Chromium + CDP | 隐藏 WebView 打开 music.163.com，注入 JS 点登录、截 canvas |
| checkToken | CDP 执行 `WM.getToken` | `loginView.evaluateJavascript` 注入同一段 JS |
| HTTP | reqwest（手动带 cookie） | `HttpURLConnection` + `CookieManager` 镜像 cookie |
| GIF → WebP | `webp_animation` crate | 页面内 `ImageDecoder` 逐帧解码 → canvas `toDataURL('image/webp')` → JS 手写 RIFF/VP8X/ANIM/ANMF 容器 |
| 回读校验 | 解析 RIFF 数 ANMF | 同一逻辑（Java `countWebpFrames`） |

## 从源码构建

### Windows 桌面版

使用 Rust MSVC 工具链和 Visual Studio C++ Build Tools。在 Windows x64 开发者终端中，从仓库根目录运行：

```powershell
cargo test --release --locked
cargo build --release --locked
```

单文件程序位于 `target\release\netease-avatar.exe`。界面及图标资源随 EXE 一起打包。

### Android 版

需要 JDK 17+、Android SDK（build-tools 35+、platforms android-34）、python3。无需 Gradle：

```bash
cd android
ANDROID_SDK_ROOT=/path/to/android-sdk bash build_apk.sh
```

产物在 `android/build/NeteaseAvatar.apk`（debug 签名，可直接安装）。构建细节、目录约定见 [android/README.md](android/README.md) 与 [android/INTEGRATION.md](android/INTEGRATION.md)。

> build-tools 必须 35 及以上：34 自带的 d8 8.2.2 编译匿名内部类会抛 NPE。

## 已知限制

- 头像规格 240 × 240，歌单封面建议 640 × 640 左右并裁成方形；上传大小上限 5 MB。
- 安卓版的动图解码依赖系统 WebView 的 `ImageDecoder`（Chromium 94+），老设备会提示升级 Android System WebView；160 帧的 GIF 转换约需十几秒。
- 关闭程序即结束登录会话（cookie 不落盘），下次需要重新扫码。
- 与网易云音乐官方无关，仅用于自己的账号或已授权账号；请勿用于批量、代刷等行为。

## 致谢与许可

本项目基于 [github.com/yuan-dev39/netease-dynamic-avatar](https://github.com/yuan-dev39/netease-dynamic-avatar)。

本仓库包含基于原项目修改的脚本，并继续沿用 [MIT 许可证](LICENSE)。早期脚本和桌面实现可在提交历史中查看。

SSZJDDM · Xeron1337
