# NeteaseDynamic-Avatar-and-Playlistcover
网易云动态头像 & 歌单封面 Console 脚本
基于 yuan-dev39/netease-dynamic-avatar 修改的独立浏览器 Console 脚本集。

无需安装 Node、Python 或浏览器扩展：登录网易云网页版，按 F12 打开 Console，粘贴脚本即可。

仅用于自己的账号，或已明确授权的账号。本项目与网易云音乐官方无关。

功能
动态头像：把 WebP动图 设置为网易云头像，跳过网页版会破坏动画的裁切接口。
动态歌单封面：把动画 WebP 设置为歌单封面，使用原始 docId 调用歌单封面接口。
上传后回读封面字节，检查 RIFF / ANMF，确认动画帧数没有被压成静态图。
纯浏览器脚本，不依赖本地服务器，不读取密码。
文件
代码块


netease-dynamic-avatar-console/
├── README.md
├── LICENSE
├── NOTICE.md
├── .gitignore
├── set-avatar-console.js
└── set-playlist-cover.js
set-avatar-console.js：动态头像脚本。
set-playlist-cover.js：歌单动态封面脚本（实验性）。
仓库不包含任何头像、封面图片或账号凭据。

快速开始
1. 准备动图
务必先把 GIF 转成动画 WebP：

头像：要求体积小于 5MB。
歌单封面：要求体积小于 5MB。长宽比例不要过大，建议保持 1:1，最好不要超过约 1.25:1（否则可能会上传失败）。
非方形封面会被裁切。
静态图也能上传，但不会动；脚本会检查帧数。
可以用上游的转换脚本：

代码块


python scripts/make_animated_webp.py input.gif avatar.webp --size 240 --quality 75
脚本地址：make_animated_webp.py

2. 设置动态头像
打开 https://music.163.com 并登录。

停留在任意 music.163.com 页面。

按 F12 打开 Console。

如果浏览器提示禁止粘贴，先输入 <code>allow pasting</code> 并回车。

打开 <code>set-avatar-console.js</code>，全选复制，粘贴到 Console，回车。

在文件选择器里选择动画 WebP。

看到下面的日志即成功：

[动态头像] ✅ 头像已提交 [动态头像] 回读魔数=RIFF 动画帧数=27

刷新个人主页，或重开网易云客户端查看。

3. 设置动态歌单封面
登录 https://music.163.com，打开任意 music.163.com 页面。

F12 打开 Console，粘贴 <code>set-playlist-cover.js</code> 并回车。

页面右下角出现「歌单动态封面」面板。

输入歌单 ID，或直接粘贴歌单编辑页链接：

3143833470 https://music.163.com/#/my/m/music/edit?id=3143833470

按回车，或点击「选择图片并上传」。

在文件选择器里选择 640×640、接近 1:1 的动画 WebP。

看到下面的日志即成功：

[歌单封面] 歌单 ID=3143833470 [歌单封面] 凭证 OK docId=... [歌单封面] NOS 上传 200 ... [歌单封面] 回读魔数=RIFF 动画帧数=27

歌单封面脚本会依次尝试以下参数组合，以提高兼容性：

代码块


coverImgId + checkToken
coverImgId + csrf_token
coverImgId
imgId + checkToken
imgId + csrf_token
工作原理
网页版头像和歌单封面在上传后都可能经过服务端裁切 / 重编码，动画 WebP 容易被压成静态 JPEG。

两个脚本都采用同一条思路：

代码块


/api/nos/token/alloc
→ 原始 WebP 字节直传 NOS
→ 用原始 docId 调设置接口
→ 回读图片字节，检查 RIFF / ANMF 帧数
设置接口不同：

头像：<code>/api/user/avatar/upload/v1</code>，参数 <code>imgid</code> + <code>checkToken</code>。
歌单封面：<code>/api/playlist/cover/update</code>，参数 <code>id</code> + <code>coverImgId</code> / <code>imgId</code>。
核心是跳过 <code>/upload/img/op</code> 这个会重编码图片的裁切接口。

验证
上传成功不等于动画保住了。脚本会自动回读封面 URL，检查：

魔数是否为 <code>RIFF</code>
WebP 块中是否有 <code>ANMF</code>
帧数是否大于 1
如果日志显示 <code>动画帧数=1</code> 或 <code>0</code>，说明服务端又压成了静态图，或者上传的不是多帧文件。

限制
歌单封面显示范围有限：网易云通常只在编辑歌单页面使用原始封面，列表、详情页和推荐位使用静态缩略图。即使上传成功，也可能只有编辑页会动。这是客户端/缩略图策略，不是脚本能完全解决的。
歌单封面会被裁成方形：长宽比例不要过大；建议 1:1，最好不要超过约 1.25:1，否则可能会上传失败，长图或宽图也会丢失主体。脚本会在控制台打印实际尺寸和长宽比，比例过大时给出警告。
歌单封面接口和参数可能随网易云版本变化，<code>set-playlist-cover.js</code> 属于实验性脚本。
头像接口的风控 key 可能轮换；如果 <code>WM.getToken</code> 返回空，需要更新脚本里的 <code>RISK_KEY</code>。
只支持自己创建或有编辑权限的歌单。
不做账号密码处理，不绕过登录，不提供 cookie。
常见问题
报错 Cannot use import statement outside a module
粘贴了 Python 文件，例如 <code>make_animated_webp.py</code> 或 <code>build_*.py</code>。浏览器 Console 只能粘贴这两个 <code>.js</code> 脚本。

报错 File chooser dialog can only be shown with a user activation
旧版脚本先用 <code>window.prompt()</code> 输入 ID，再打开文件选择器；prompt 会消耗浏览器用户手势。新版已改成页面内面板：输入 ID 后点击「选择图片并上传」，或按回车让文件选择器在同一个用户手势里打开。若仍被拦截，直接用鼠标点按钮。

WM.getToken 返回空
风控 key 可能轮换了。到 <code>pt_profile_update.js</code> 里搜索 <code>WM.getToken(</code>，把新的 key 填到脚本的 <code>RISK_KEY</code>。

NOS 返回 4xx
上传 token 过期（约 1 小时），重新运行脚本即可。

封面还是静态
先确认脚本日志里的帧数：

帧数为 0/1：源文件不是多帧，或服务端重编码。
帧数大于 1 但页面不动：显示位置使用了静态缩略图，属于客户端限制。
docId 和 avatarImgId 不一致
正常。服务端会派生头像图片 ID，以接口返回的 <code>avatarUrl</code> 为准。

安全
脚本只在 music.163.com 页面内请求上传凭证，不向第三方发送 cookie。
不要把 <code>MUSIC_U</code>、<code>token</code>、<code>checkToken</code> 提交到 GitHub、截图或聊天记录。
不要用本项目上传违规内容。
只操作自己的账号，或已获得明确授权的账号。
与上游的差异
本项目基于 yuan-dev39/netease-dynamic-avatar：

保留上游的 NOS 直传、跳过 <code>/upload/img/op</code> 的思路。
新增歌单动态封面脚本 <code>set-playlist-cover.js</code>。
歌单封面脚本增加页面内 ID 输入面板，避免 <code>prompt()</code> 导致文件选择器无法打开。
歌单封面接口增加 <code>coverImgId</code> / <code>imgId</code>、<code>checkToken</code> / <code>csrf_token</code> 多组参数兼容尝试。
两个脚本都保留回读字节、检查 ANMF 帧数的验证步骤。
重写 README，补充限制、排查和安全说明。
原项目的协议与逆向记录见 references/protocol.md。

本仓库包含基于原项目修改的脚本，继续使用 MIT License。
原始版权声明见 <code>LICENSE</code> 和 <code>NOTICE.md</code>。
本项目与网易云音乐官方无关。使用前请确认你拥有对应账号和歌单的操作权限。
