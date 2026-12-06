# 网易云动态头像 & 歌单封面（桌面端）

一个 Windows 桌面小工具：把 **GIF / 动画 WebP** 设成网易云音乐的**动态头像**和**动态歌单封面**，不用再打开浏览器、按 F12、往 Console 里粘脚本。

> 网页版上传会走服务端的 `/upload/img/op` 裁切接口，动图会被重编码成一张静态 JPEG。
> 本工具跳过这一步：**原始动画 WebP 直传 NOS，再用原始 docId 调设置接口**，最后回读线上图片校验 `ANMF` 帧数。

![界面截图](assets/screenshot.png)

## 特性

- **扫码登录**：软件内显示二维码，网易云音乐 App 扫一下即可；登录态保存在本机，换号前会自动退出旧会话。
- **GIF → 动画 WebP**：尺寸可选「原始尺寸 / 240 / 400 / 640 / 800」，自动压到 5MB 以内，左上角缩略图按原帧率循环预览。
- **已是 WebP 就原样上传**：不做二次编码，画质不损失。
- **软件内歌单列表**：登录后直接列出你账号下的歌单（带封面缩略图），点「我的歌单（N）」可收起/展开；选中即显示名字、封面、歌曲数。
- **任意歌单可识别**：粘贴歌单 ID 或编辑页链接，自动读取歌单名与封面。
- **上传后自检**：回读线上图片，校验 `RIFF`/`WEBP` 与 `ANMF` 帧数，确认动图真的保住了。

## 环境要求

| 项 | 说明 |
|---|---|
| 系统 | Windows 10 / 11 |
| 浏览器 | 系统自带 **Microsoft Edge**（后台无窗口运行，只用来取风控令牌 `checkToken`，不会弹窗口） |
| Python | 3.10+（仅运行源码时需要） |

## 快速开始

### 用打包好的程序

双击 `网易云动态头像-单文件.exe` 即可（首次启动 5–10 秒）。

> 单文件版会在 exe 旁边自动建 `tmp` 解压运行，所以别放在 `C:\Program Files` 这类没有写权限的目录。

### 从源码运行

```bash
pip install -r requirements.txt
python app.py
```

## 使用

1. **登录**：左侧出现二维码，用网易云音乐 App 右上角「扫一扫」并确认。
   扫不上码时，点「扫不上码？用浏览器窗口扫码登录」，在弹出的 Edge 窗口里正常登录即可，状态会自动同步回来。
2. **准备图片**：
   - GIF：点「选择图片」→ 选输出尺寸 → 「转换成动画 WebP」；
   - 已经是动画 WebP：选进来会显示「原文件模式」，直接上传即可。
3. **上传**：
   - 换头像：选「换头像」→ 点「上传」；
   - 换歌单封面：选「换歌单封面」→ 选列表里的歌单（或粘贴 ID 识别）→ 点「上传」。
   日志里出现 `回读 动画帧数=27` 就说明成功了。
4. 刷新个人主页 / 编辑歌单页查看效果（客户端可能需要重开）。

## 工作原理

```
登录    GET  /api/login/qrcode/unikey?type=1
        GET  /api/login/qrcode/client/login?key=…&type=1    → 800/801/802/803

上传    POST /api/nos/token/alloc            → bucket / objectKey / token / docId
        POST {nosup}/{bucket}/{objectKey}    → 原始动画 WebP 直传（x-nos-token）
        POST /api/user/avatar/upload/v1      → imgid + checkToken        （头像）
        POST /api/playlist/cover/update      → id + coverImgId / imgId   （歌单封面）

校验    GET  线上图片 → 检查文件头 RIFF/WEBP 与 ANMF 块数量
```

**关于 `checkToken`**：头像接口要求一个约 170 字符的风控令牌，由页面里的 `WM.getToken(RISK_KEY, cb)` 生成，
纯 HTTP 无法复现，所以程序会用无头 Edge 打开网易云页面取一次令牌。其余所有请求都由本机程序直接发出，
页面崩不崩都不影响登录、歌单和上传。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| 扫码后没反应 | 看日志：`等待扫码…(801)` → 手机没扫到；`已扫码，待确认(802)` → 手机没点确认；`已确认(803)` 但没登录 → Cookie 没取到，换「浏览器窗口扫码登录」 |
| 换号扫不上 | 程序会在生成新码前自动退出旧会话；仍不行就点「退出登录」再扫 |
| 日志提示 `checkToken 未获取` | 网易云轮换了风控 key，改 `netease.py` 顶部 `RISK_KEY` |
| 提示「无法创建临时目录」 | 单文件版解压目录不可写：换到桌面/D 盘，或用文件夹版 |
| 歌单封面在列表页是静的 | 列表/推荐位使用静态缩略图，这是网易云的显示策略；详情页、编辑页会动 |
| 上传成功但只有 1 帧 | 源文件本身是静态的，或服务端二次编码，日志会打帧数 |

## 项目结构

```
app.py              PySide6 界面与交互
netease.py          登录 / 歌单接口 / NOS 直传 / 回读校验 / GIF→WebP
cdp.py              极简 Chrome DevTools Protocol 客户端
webjs.py            页面侧 JS 片段
assets/style.qss    全部外观样式（改 UI 只改这个文件）
assets/icon.*       图标
README-UI.md        改 UI 的位置索引
build.bat           一键打包
```

## 打包

```bat
:: 文件夹版
pyinstaller --noconfirm --onedir --windowed --name "网易云动态头像" ^
  --icon assets/icon.ico --add-data "assets;assets" app.py

:: 单文件版（解压目录放到 exe 旁边，避免 %TEMP% 不可写）
pyinstaller --noconfirm --onefile --windowed --name "网易云动态头像-单文件" ^
  --icon assets/icon.ico --add-data "assets;assets" --runtime-tmpdir tmp app.py
```

## 隐私与安全

- 只在 `music.163.com` 域名下使用 Cookie；不发往任何第三方。
- 不读取账号密码；登录 Cookie 保存在本机 Edge 用户数据目录（Chromium 加密存储）。
- 图片只上传到你自己的网易云 NOS 空间和对应的头像/歌单。
- 仅用于自己的账号，或已获得明确授权的账号。

## 已知限制

- 歌单封面会被服务端裁成方形，长宽比建议 ≤ 1.25:1，否则可能失败或被裁掉主体。
- 短信验证码登录接口需要额外风控参数，纯接口方案不可行，目前只支持扫码。
- 风控 key 会轮换，接口也可能变动，出现异常时以日志为准。

## 许可与致谢

- NOS 直传方案与协议记录来自 [yuan-dev39/netease-dynamic-avatar](https://github.com/yuan-dev39/netease-dynamic-avatar)（MIT）。
- 本项目使用 MIT License，详见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)。
- 与网易云音乐官方无关。
