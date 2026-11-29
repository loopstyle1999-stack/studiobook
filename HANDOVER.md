# 交接文档 · studiobook

> 写给下一位接手的人（或 AI）。目标：**30 分钟内能跑起来、看懂结构、知道哪里不能碰**。
> 最后更新：2026-11-27

---

> ✅ 本轮改版已提交并推送到 `main`（见 `git log` 最新一条）。正常情况工作区是干净的；
> 若 `git status` 显示有改动，那是接手之后新做的，提交前先确认是自己的改动。

---

## 0. 一句话现状

一个自托管的「小型工作室课程预约 + 会员管理」应用：Python(Flask) + SQLite，单进程，
支持多机构（每个机构一套独立数据库 + 一个邀请码），学员端是手机优先的网页（可加到主屏），
教师端是后台。**视觉与交互在 2026-11-27 做过一次大改（Paper & Ink 风格 + 动效 + 无刷新交互）**，
改动已提交并推送到远端（见第 13 节）。

- 本地路径：`D:\workbuddy\studiobook`
- 远端：`https://github.com/loopstyle1999-stack/studiobook`（分支 `main`）
- 规模：Python 约 3600 行（其中 `i18n.py` 1071 行是三种语言的文案），前端 2 个文件（`app.css` 960 行 / `app.js` 944 行），24 个模板
- 测试：91 个，全部通过（`python -m pytest -q`，约 25 秒）

---

## 1. 怎么跑

Windows 上最省事：

```
双击 D:\workbuddy\studiobook\start.bat        # 仅本机 http://127.0.0.1:5000
双击 D:\workbuddy\studiobook\start-lan.bat     # 同 Wi-Fi 可访问，会打印局域网地址
```

手动跑（任意平台）：

```bash
cd D:\workbuddy\studiobook
.venv\Scripts\python.exe -m studiobook.app     # 或 pip install -e . && python -m studiobook.app
```

环境变量：

| 变量 | 作用 | 默认 |
|---|---|---|
| `STUDIOBOOK_DB` | 主数据库路径 | `studiobook.db` |
| `PORT` | 端口 | `5000` |
| `STUDIOBOOK_HOST` | 绑定地址，`0.0.0.0` 对外 | `127.0.0.1` |
| `STUDIOBOOK_ADMIN_PASSWORD` | 覆盖管理员密码 | 读 `admin-password.txt` |
| `STUDIOBOOK_SECRET` | Flask session 密钥 | 读 `.secret-key` |
| `STUDIOBOOK_BRAND` | 未登录时显示的品牌名 | `跃动` |

登录账号（本地演示库）：

- 教师端：`admin@local` / `studio2026`（`admin-password.txt`，该文件不入库）
- 学员端：`chensy@example.com`（密码哈希在 `registry.db` 的 `users` 表；忘了就用下面一行重设）

  ```python
  from studiobook.registry import Registry
  r = Registry("D:/workbuddy/studiobook/registry.db")
  print(r.set_user_password(1, "newpass123"))   # 1 = users.id
  ```

⚠️ **改模板必须重启进程**。Flask 以非 debug 模式启动，Jinja 模板有缓存；
改 CSS/JS 不用重启，改 `.html` 或 `.py` 必须重启。

---

## 2. 30 分钟上手路线

按这个顺序读，别从 `core.py` 第一行开始：

1. `README.md` — 产品是什么、数据怎么组织
2. `studiobook/app.py` 的 `create_app()` — 装配、租户路由、session 里放了什么
3. `studiobook/portal.py` — 学员端所有页面（最短的一个模块，最好懂）
4. `studiobook/admin.py` — 教师端路由（长，但都是「取数据 → 渲染」）
5. `studiobook/core.py` — 业务规则（预约、课时、候补、退款），**只读不改**
6. `studiobook/templates/me_home.html` + `admin_today.html` — 两个最复杂的页面
7. `studiobook/static/app.css` 顶部 30 行（设计 token）+ 文末动效/交互分节
8. `studiobook/static/app.js` 文末 4 个 IIFE（动效、交互、面板、拖拽、签到台）

---

## 3. 代码地图

```
studiobook/
├─ app.py        装配：create_app()、租户路由、登录/注册、manifest、多机构切换
├─ core.py       ★ 业务核心：Studio 类，一个实例 = 一个机构（不含租户概念）
├─ registry.py   账号层：users / groups / admins / memberships，只回答「你是谁、看哪个机构」
├─ db.py         建表 SQL 与连接
├─ admin.py      教师端路由（/admin/*）
├─ portal.py     学员端路由（/me/*）
├─ api.py        JSON API（HTTP Basic，用户 admin），供脚本/外部调用
├─ web.py        小工具：to_int、flash_result、redirect_back、layout_week（周视图排布）
├─ i18n.py       三种语言的全部文案（en / zh-Hant / zh-Hans）
├─ static/
│  ├─ app.css    设计系统 + 组件 + 动效 + 交互层（960 行，分节注释清楚）
│  ├─ app.js     全部前端行为（944 行，末尾 5 个独立 IIFE）
│  ├─ sw.js      Service Worker，缓存版本号 studiobook-v8
│  └─ icon-*.png 应用图标（墨底/纸白/朱红，本轮重新上色）
└─ templates/
   ├─ admin_base.html / base_public.html   两个骨架
   ├─ admin_*.html                         教师端页面
   ├─ me_*.html                            学员端页面
   └─ _flash / _icons / _lang / _tabbar    片段
```

**关键设计**：`Studio` 只管一个机构，所以排课、课时、候补、报表里**没有租户过滤条件**；
`registry` 负责「当前这个人属于哪个机构」，`app.py` 的 `studio_for(group_id)` 按机构取对应的
`Studio` 实例。新增功能时**不要把 tenant_id 混进 core 的 SQL**，会破坏这个边界。

---

## 4. 数据模型

两套库：

```
registry.db                 账号、机构、管理员、成员关系（全局唯一）
studiobook.db               机构 #1（最早的库）
tenants/tenant-xxxxxxxx.db  之后新建的每个机构一个文件
```

机构库的表：

| 表 | 说明 |
|---|---|
| `members` | 会员（`credits` 列是历史遗留，**实际余额看 `purchases`**） |
| `classes` | 课程（`starts_at` 是 `YYYY-MM-DD HH:MM` 字符串，`duration_min` 分钟） |
| `bookings` | 预约（`status`: booked / attended / no_show；**取消是删行**，不是改状态） |
| `waitlist` | 候补队列（按 id 顺序） |
| `purchases` | 课时包/会员卡（`credits_total` / `credits_left`） |
| `credit_log` | 课时变动流水 |
| `pets` | 会员的养成宠物：`xp` / `treats` / `streak` / `last_checkin` / `last_fed`，首次访问自动建行；连续打卡满 7 天自动送 1 次课时（走 `add_credits`） |
| `plans` / `class_types` / `instructors` / `settings` | 配置类 |

**课时是「买断 + 扣减」模型**：`book()` 从某个 purchase 扣 1，`cancel()` 在允许的窗口内退回。
`members.credits` 基本不用，别拿它算余额。

**候补会自动补位**：`cancel()` 末尾调用 `_promote(class_id)`，把队首转成正式预约（静默，无通知）。

---

## 5. 视觉系统：Paper & Ink

改样式前先读 `app.css` 顶部的 token 块。核心约定：

| Token | 亮色 | 暗色 | 用途 |
|---|---|---|---|
| `--bg` | `#f0ece1` | `#14120d` | 暖纸底 |
| `--surface` | `#fcfaf4` | `#1b1812` | 卡片纸片 |
| `--line` | `#d6cdba` | `#35301f` | 发丝线 |
| `--text` | `#16130e` | `#f2ecdd` | 墨色文字 |
| `--brand` | `#bf4327` | `#e8674a` | 朱红强调 |
| `--radius` | `2px` | | 全站直角 |

规则（改的时候别破坏）：

- **不用圆角、不用阴影、不用渐变**；卡片 = 纸色 + 1px 发丝线
- 主按钮是**墨色实心**，hover 时朱红从底部扫上来（`::after` + `translateY`）
- 标题用衬线显示字族（Latin 衬线 + 中文黑体混排），数字用 Georgia 旧式数字
- 小标签是「字距拉开的大写微字」（`.pill` / `h2` / `.nav a`）
- 全局纸纹：`body::after` 一层 SVG 噪点（`opacity .05`）
- 暗色模式靠 `@media (prefers-color-scheme: dark)`，所有颜色都必须走变量

---

## 6. 动效与交互清单（都在 `app.css` / `app.js` 末尾）

| 能力 | 触发 | 实现要点 | 降级 |
|---|---|---|---|
| 背景光晕漂移 | 常驻 | `body::before` 三层 radial-gradient + `transform` 动画 34s | 减少动效时停 |
| 滚动渐入 | 进入视口 | `IntersectionObserver` 加 `.reveal` → `rise-in` 动画 | 无 JS 直接可见 |
| 数字滚动 | KPI 进入视口 | `requestAnimationFrame` + 缓动，保留 ¥/%/千分位 | 直接显示 |
| 图表生长 | 卡片进入 | `.spark i` `scaleY` 动画 | — |
| 跨页过渡 | 页面跳转 | `@view-transition { navigation: auto }`（Chromium 126+） | 其它浏览器直接跳 |
| 无刷新切日期 | 点日历/筛选 | `[data-swap]` 区域 fetch + `DOMParser` + `replaceChild` + `pushState` | fetch 失败整页跳 |
| 预约/取消无跳转 | 表单 `data-async` | `FormData(form, submitter)` POST → 抽 `.flash` 变 toast → 替换区域 | 失败只提示 |
| 课时飞入 | 预约成功 | Web Animations API，34px 方块从按钮飞到课时计数 | 减少动效时隐藏 |
| 命令面板 | `Ctrl/⌘ + K` | 从 `.side .nav` 自动生成条目（跟随 i18n） | — |
| 拖拽换时间 | 拖课程块中间 | pointer 事件 + `elementFromPoint` 找列 + 15 分钟吸附 | 保留点击进详情 |
| 拖底边改时长 | 拖课程块底部 10px | 同上，改 `height` 即分钟数，POST `/resize` | — |
| 实时座位数 | 每 15s | `GET /admin/live` 轮询，只改文本 + 闪一下 | 后台标签页暂停 |
| 前台签到台 | `/` 聚焦输入 | 客户端筛选 `[data-booking]`，回车 POST `/mark` | — |
| 光标聚光 | 鼠标在卡片上 | `pointermove` 设 `--mx/--my`，`.card::after` 径向渐变 | 触屏关闭 |
| 墨晕背景 + 宠物 | 常驻（公开页） | `flow.js`：canvas 30fps 漂移；宠物宽屏悬浮在左侧留白、窄屏停靠进顶栏；点开是打卡/喂食卡片，Lv.3 起加围巾、Lv.5 起加头顶标记 | 减少动效时都隐藏 |

所有动效统一在 `@media (prefers-reduced-motion: reduce)` 里降级，**新加的动效也要遵守**。

---

## 7. 本轮新增/改动的后端接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/admin/classes/<id>/move` | 拖拽换时间；fetch 请求返回 JSON（含已翻译 message），否则 flash + 302 |
| POST | `/admin/classes/<id>/resize` | 拖底边改时长，5–600 分钟校验 |
| GET | `/admin/live?week=YYYY-MM-DD` | 一周的 `{id: {b,c,w,left}}` 座位快照，给轮询用 |
| POST | `/admin/bookings/<id>/mark` | 原有签到接口，**新增** fetch 时返回 JSON |
| GET | `/me/pet` | 学员宠物状态 + 已翻译的 `labels`（卡片文案全部由服务端给，JS 不存文案） |
| POST | `/me/pet/checkin` | 每日打卡：+6 xp、+1 小食、连续天数（隔天断则重置为 1），当天重复返回 409 |
| POST | `/me/pet/feed` | 喂食：-1 小食、+10 xp；没小食返回 409 |

新增的 `Studio` 方法：`move_class()` / `resize_class()`。
JSON 分支的写法是统一的，新接口照抄即可：

```python
result = studio.xxx(...)
if request.headers.get("X-Requested-With") == "fetch":
    payload, status = result
    message = translate(current_lang(), "some_key" if status < 400 else payload.get("code", "error"))
    return jsonify(ok=status < 400, message=message, **payload), status
flash_result(result, "some_key")
return redirect(url_for("admin_xxx"))
```

---

## 8. 约定与红线

1. **i18n 三语必须齐**。`tests/test_api.py` 会检查每种语言都有全部键，少一个就红。
   加文案：在 `i18n.py` 三个字典里各加一行，键名一致。
2. **改完必须跑测试**：`.venv\Scripts\python.exe -m pytest -q`，91 个用例。
3. **不要提交** `*.db`、`registry.db`、`tenants/`、`.secret-key`、`admin-password.txt`（`.gitignore` 已处理，别手滑 `git add -f`）。
4. **不要在 core 里加租户条件**（见第 3 节）。
5. **不要用整页刷新替代已有的局部刷新**，那会退化体验；新页面要局部更新时复用 `[data-swap]` 模式。
6. **改模板要重启**；改 CSS/JS 不用，但要记得 `sw.js` 的 `CACHE` 版本号 +1，否则装过 PWA 的用户拿到旧样式。
7. **动数据要小心**：这个库是演示数据，但删预约行**不会退课时**（退款在 `_refund()` 里改 `purchases.credits_left`）。撤销测试预约请用 `studio.cancel(id, refund=True)`，别直接 DELETE。

---

## 9. 踩过的坑（都是真踩的）

| 症状 | 原因 | 修法 |
|---|---|---|
| 拖课程块完全没反应 | `<a>` 默认可拖拽，浏览器启动原生 DnD，把 `pointermove` 全吞了 | 网格上 `addEventListener("dragstart", e => e.preventDefault())` |
| 拖完自动弹出「新增课程」 | 松手后浏览器补发一次 click，落点在空列上 | 捕获阶段无条件吞掉拖拽后的那一次 click（`suppressClick` 标志） |
| 预约变成「候补」/按钮值丢失 | `new FormData(form)` 不含 submitter 的 `name/value` | 用 `new FormData(form, event.submitter)`，并兜底 `append` |
| 选中日期被 hover 盖成灰色 | `.cal-d:not(.dead):hover` 的权重高于 `.cal-d.on` | 收窄为 `:not(.on):not(.today):hover` |
| 删了预约课时没退 | 取消是「删行 + 单独退款」，直接 DELETE 只删行 | 走 `studio.cancel(..., refund=True)` |
| 截图全是半透明 | 截到了 `rise` / 渐入动画中间态 | 加 `--force-prefers-reduced-motion` 或延长 `--virtual-time-budget` |
| 手机截图右侧被裁 | Edge headless 最小窗口宽度约 500px | `--window-size` 至少 500，或用 Playwright 的 `viewport` |
| `ffmpeg` 输出 `/tmp/x.png` 找不到 | Windows 上落到 `D:\tmp\` | 一律用绝对路径 |
| 改模板不生效 | 非 debug 模式模板缓存 | 重启进程 |
| 跨页过渡偶尔不触发 | 只在 Chromium 126+ 且同源导航生效 | 属正常降级，别当 bug 追 |

---

## 10. 怎么验证（不用打开浏览器手点）

**跑测试**

```bash
cd D:\workbuddy\studiobook && .venv\Scripts\python.exe -m pytest -q
```

**登录态注入（Playwright，已装在 `.venv` 里）**

```python
import os, sqlite3
os.environ["STUDIOBOOK_DB"] = "D:/workbuddy/studiobook/studiobook.db"
from studiobook.app import create_app
from playwright.sync_api import sync_playwright

app = create_app()
reg = sqlite3.connect("registry.db"); reg.row_factory = sqlite3.Row
admin = reg.execute("SELECT * FROM admins LIMIT 1").fetchone()

with app.test_client() as c:
    with c.session_transaction() as s:
        s["admin"] = True; s["admin_id"] = admin["id"]; s["admin_group"] = admin["group_id"]
        c.get("/admin")
    cookie = c.get_cookie("session").value        # 学员端改成 user_id/group_id/member_id

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_cookies([{"name": "session", "value": cookie, "domain": "127.0.0.1", "path": "/"}])
    page = ctx.new_page()
    page.goto("http://127.0.0.1:5055/admin/today")
```

**录视频**（带登录态的动效实录）

```python
ctx = b.new_context(viewport={"width":1280,"height":800},
                    record_video_dir="D:/workbuddy/studiobook/_rec",
                    record_video_size={"width":1280,"height":800})
# ... 操作 ...
ctx.close()   # 关闭时才会写盘，得到 webm
```

转码（`D:\ffmpeg\bin\ffmpeg.exe`）：

```bash
ffmpeg -i in.webm -vf "scale=1280:800:flags=lanczos" -c:v libx264 -crf 21 \
       -preset medium -pix_fmt yuv420p -movflags +faststart -y out.mp4
```

**不开浏览器看页面**：`app.test_client()` 渲染成 HTML，把 `/static/` 换成
`http://127.0.0.1:PORT/static/` 再用无头浏览器截图（模板改动必须重启才有新 HTML）。

**无头浏览器路径**：`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`

---

## 11. 已知技术债

1. **没有 CSRF 之外的接口防护**：`/admin/live` 是 GET 且只读，问题不大；但新加写接口请务必带 `csrf`。
2. **轮询而不是推送**：15 秒一次，多开几个后台标签会有点浪费。真要实时可换 SSE，但 Flask 单线程要注意。
3. **候补补位是静默的**：被补上的人不会收到任何提示，只能下次打开才发现。这是产品缺口（见第 12 节）。
4. **周视图重叠排布**：`layout_week()` 是简单的贪心分道，大量重叠时会很窄；拖拽后靠整块重渲染，没做增量布局。
5. **拖拽只支持鼠标/触屏的 pointer 事件**，没做键盘替代操作（无障碍缺口）。
6. **`members.credits` 历史列仍在**，容易误用。
7. **演示库里有一条测试留下的预约**（`bookings.id=575`，class 92），是为了平衡早期一次误删的种子预约，课时数已对齐（12）。介意可以删掉并相应加回课时。
8. **没在真实手机（iOS Safari / Android Chrome）上回归过**：滚动渐入、`sticky`、`backdrop-filter`、
   `@view-transition` 在移动端表现可能不同，动手前先用真机过一遍学员端主流程。

---

## 12. 建议的下一步（按性价比排序）

1. **候补补位通知**：`_promote()` 现在只返回 member_id 列表。可加 `notifications` 表或给
   `bookings` 加 `promoted_at`，在学员端首页顶部显示「你已从候补转为正式预约」的可关闭横幅。
   注意：`_promote` 在 `cancel()` 的事务里，写通知要在同一事务内。
2. **学员端签到二维码**：`/me/bookings` 每条预约生成一个短码（booking id + HMAC），
   前台扫码即可签到，替代手输姓名。扫码端可复用 `/admin/today` 的 desk 模块。
3. **报表同比与导出图表**：`admin_reports.html` 已有柱状图与 CSV 导出，可加「与上周/上月对比」
   与 PNG/SVG 导出（纯前端 canvas 即可）。
4. **课表周视图键盘操作**：拖拽目前只能鼠标。可用「选中课程块 → 方向键移动 15 分钟 → Enter 保存」补齐。
5. **移动端签到**：`.tg` 在 <980px 会隐藏成 agenda 列表，拖拽在手机上没有入口，可考虑长按菜单「改时间/改时长」。

---

## 13. 本轮（2026-11-27）改动清单

改动文件 14 个：

```
studiobook/app.py                        manifest 配色
studiobook/core.py                       + move_class / resize_class
studiobook/admin.py                      + /move /resize /live，mark 支持 JSON
studiobook/i18n.py                       + class_moved / class_resized / e_duration
                                            / desk_search / desk_hint / desk_none / checked_in
studiobook/static/app.css                重写 + 动效层 + 交互层 + 签到台 + 缩放/实时
studiobook/static/app.js                 + 动效 / 交互 / 面板 / 拖拽 / 签到台 五个模块
studiobook/static/sw.js                  CACHE v4 → v8
studiobook/static/icon-192.png           重新上色
studiobook/static/icon-512.png           重新上色
studiobook/static/apple-touch-icon.png   重新上色
studiobook/templates/base_public.html    theme-color 支持深色
studiobook/templates/me_home.html        + [data-swap] 容器、data-async 表单
studiobook/templates/me_bookings.html    + [data-swap] 容器、data-async 表单
studiobook/templates/admin_today.html    签到台 + 行数据属性 + 已签到标签
```

截图与录像产物（在**另一个目录**，不在仓库里）：
`D:\workbuddy\2026-11-27-15-42-59\design-review\`
（01–06 改版前后对照图，07–14 动效与交互实录 mp4）

---

## 14. 交接检查清单

接手后先确认这几件事，能省掉大半弯路：

- [ ] `pytest -q` 是 91 passed
- [ ] 双击 `start.bat` 能打开登录页，`admin@local / studio2026` 能进后台
- [ ] 改一行 `app.css` 刷新能看到变化；改一行模板**重启后**才看到变化
- [ ] 学员端 `chensy@example.com` 能进课表，点日期不刷新页面
- [ ] 后台课表能拖动课程块、能拖底边改时长、能看到 `● LIVE`
- [ ] `Ctrl+K` 能呼出命令面板
- [ ] 知道 `*.db` 不入库、删预约不退课时、i18n 三语必须齐

有疑问先看 `README.md` 和本文第 9 节；再不行就 `git log -p` 看最近一次改动。
