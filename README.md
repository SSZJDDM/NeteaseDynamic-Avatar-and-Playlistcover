# 网易云动态头像&歌单封面

Windows 桌面工具。导入动图、预览并转换为动画 WebP，将它设置为网易云音乐的动态头像或自建歌单封面。

本程序免费提供。请留意第三方收费或倒卖。本项目与网易云音乐官方无关，请仅用于你自己的账号或已获明确授权的账号。

## 功能

- **官网扫码登录**。使用网易云音乐 App 扫码并在手机上确认。需要进一步验证时，可以打开官网窗口完成。
- **动图预览与转换**。支持 GIF、WebP、PNG、APNG 和 JPEG。导入和转换后都可预览动图，支持调整尺寸、画质及透明补边。
- **原样上传动画 WebP**。符合要求的 WebP 可以直接上传。头像和歌单封面均支持上传后回读，检查线上图片是否保留动画。
- **歌单识别**。从自建歌单列表选择，也可以粘贴歌单链接或输入 ID。

## 使用

程序适用于 Windows 10／11 x64，需要系统 WebView2 Runtime，以及 Microsoft Edge 或 Google Chrome。

1. 双击程序，首次使用时阅读提示并点击「我知道了」。
2. 用网易云音乐 App 扫描二维码，并在手机上确认登录。
3. 点击「选择动图」。可直接使用小于或等于 5 MB 的动画 WebP，也可先转换、预览或另存。
4. 选择头像或歌单封面后上传。歌单封面建议使用方形图片。
5. 查看日志的线上回读结果。关闭程序会结束本次登录会话，下次打开时重新扫码。

## 从源码构建

使用 Rust MSVC 工具链和 Visual Studio C++ Build Tools。在 Windows x64 开发者终端中，从仓库根目录运行：

```powershell
cargo test --release --locked
cargo build --release --locked
```

单文件程序位于 `target\release\netease-avatar.exe`。界面及图标资源随 EXE 一起打包。

## 贡献与致谢

- [SSZJDDM](https://github.com/SSZJDDM) · 原仓库维护与早期实现。
- [Xeron1337](https://github.com/Xeron1337) · 桌面程序重构、动图预览与单文件构建。

本仓库沿用 [MIT 许可证](LICENSE)。早期脚本和桌面实现可在提交历史中查看。
