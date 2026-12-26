# 交接文档 · studiobook

> 写给下一位接手的人（或 AI）。目标：**30 分钟内能跑起来、看懂结构、知道哪里不能碰**。
> 最后更新：2026-12-03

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
- 规模：Python 约 5000 行（其中 `i18n.py` 1395 行是三种语言的文案），前端 2 个文件（`app.css` 1616 行 / `app.js` 944 行），30 个模板
- 测试：238 个，全部通过（`python -m pytest -q`，约 87 秒）

---

## 1. 怎么跑

Windows 上最省事：

```
双击 D:\workbuddy\studiobook\start.bat        # 仅本机，自带一个独立窗口
双击 D:\workbuddy\studiobook\start-lan.bat     # 同 Wi-Fi 可访问，会打印局域网地址
双击 D:\workbuddy\studiobook\make-shortcut.bat # 桌面图标（可选，做一次就行）
```

`start*.bat` 现在调 `studiobook.desktop`（不是 `studiobook.app`）：它会挑空闲端口、
开 Edge/Chrome 的 `--app` 窗口、识别已在运行的实例。只想跑纯服务端（服务器/容器）还是用：

```bash
.venv\Scripts\python.exe -m studiobook.app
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
| `STUDIOBOOK_WEBHOOK_URL` | 通知外发地址（群机器人/短信网关） | 空 = 不发 |
| `STUDIOBOOK_WEBHOOK_KIND` | `json` 或 `wecom`（企业微信群机器人结构） | `json` |
| `STUDIOBOOK_OUTBOX_LANG` | 外发提醒的语言 | `zh-Hans` |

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
- **字体是圆体系**（2026-12 改）：`--font-sans` = Quicksand → ZCOOL KuaiLe → YouYuan；
  `--font-display` = Quicksand → ZCOOL KuaiLe。Latin 与数字走 Quicksand，中文走站酷快乐体，
  幼圆只作兜底。Quicksand 的 woff2（28KB）放在 `static/fonts/`，站酷快乐体按 Google 的
  93 个 unicode-range 切片放在 `static/fonts/zcool/`，CSS 是 `static/fonts/zcool.css`
  ——**切片必须按 CSS 里出现的顺序下载并对应命名**，顺序错了字符会静默回落到黑体（踩过）。
- 检查台号码等需要逐字辨认的地方仍走 `ui-monospace`，不要跟着换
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

**课时计数器（学员端顶栏）**：`templates/_credits.html` 一个片段，`me_home` / `me_bookings` / `me_account` 用
`{% with member = d.member %}{% include "_credits.html" %}{% endwith %}` 引入。结构是 `<b>数字</b><span>标签</span>`，
样式在 `app.css` 的 `.credit-chip`：数字用 `--font-display`（Quicksand）撑视觉重量，标签缩到 `.56rem` 等宽字距，两者之间一根
1px 短竖线分隔，**不加外框**（原来的全包围框 + 26px 主题按钮会变成两个互相抢的按钮）。
文案走 `credits_word` / `credit_one` / `credits_none` 三个 key（英文 Credits / Credit left / No credits），
余额 0 时整块加 `.low` 变朱红。`plans` 里不限次时数字位是 `∞`、标签换 `unlimited`。
`app.js` 的 `swapRegion()` 是**克隆子节点**而不是写 `textContent`——不然无刷新预约后 `<b>`/`<span>` 结构会被抹平。

**课时套餐卡 = 水箱（`me_account.html` 的 `.planbox`）**：每张卡是一只能装水的箱子，水位 = `credits_left / credits_total`。
模板算好百分比塞进内联 `--lvl`，CSS 用 `--h: calc(var(--lvl) * .88)` 换算成实际高度（留 12% 空气，水线永远不贴边）。
水面是两层 `mask` 波浪（160px / 104px 两个周期，9s 与 13s 反向漂移），水色是主题令牌 `--water` / `--water-deep`
（浅色 `#2f6b8a` 28%/46%，深色 `#7fc3d4` 20%/34%）；水里还有缓慢横移的高光 `::before` 和三颗上浮气泡。
文字**贴底对齐**（`align-items: flex-end`），水从底部涨上来，所以文字永远在水里，水线只在它上方移动。
空卡（`lvl == 0`）不渲染波浪层，换成 `.tank.empty` + 一条底线，卡片保持不透明——**不要**再写 `background: transparent`，
那会让天空背景透上来（这是上一版被吐槽的点）。已用完的卡底部小字换 `credits_used_up`。

**天空按钮 = 唯一的显示开关**（`app.js` 末尾的 `Sky` 模块，模板是 `_sky.html`）：一个键 `localStorage.sky`
（morning / afternoon / night），顶栏一个按钮循环三态。**UI 主题由它推导**：`night` → `data-theme="dark"`，
其余 → `light`。这不是偷懒——夜晚如果只换背景不换界面，深色文字会落在深色天空上看不见（踩过）。
所以**没有独立的主题按钮了**，`_theme.html` 已删，别再单独加回来。
首屏由 head 内联脚本用同一套推导先定好，避免闪一下；`sky` 没存过时按「系统深色 ? night : 小时数」给初值，
每分钟复查一次，标签页开着跨过正午会自动从早漂到午。

| 命令面板 | `Ctrl/⌘ + K` | 从 `.side .nav` 自动生成条目（跟随 i18n） | — |
| 拖拽换时间 | 拖课程块中间 | pointer 事件 + `elementFromPoint` 找列 + 15 分钟吸附 | 保留点击进详情 |
| 拖底边改时长 | 拖课程块底部 10px | 同上，改 `height` 即分钟数，POST `/resize` | — |
| 实时座位数 | 每 15s | `GET /admin/live` 轮询，只改文本 + 闪一下 | 后台标签页暂停 |
| 前台签到台 | `/` 聚焦输入 | 客户端筛选 `[data-booking]`，回车 POST `/mark` | — |
| 光标聚光 | 鼠标在卡片上 | `pointermove` 设 `--mx/--my`，`.card::after` 径向渐变 | 触屏关闭 |
| 天空背景 | 常驻（公开页 + 后台） | **三种互不混合的背景，用顶栏按钮切换**：`data-sky=morning`（冷蓝 + 左上半隐的太阳）、`afternoon`（整片暖橙 + 右中暖太阳，不含蓝色）、`night`（深蓝星空 + 月亮）。背景、云色、风筝投影、太阳/星星全部只看 `data-sky`，不看主题。`#flow-bg` 是纯 CSS 渐变；`flow.js` 生成云 / 7 只风筝（窄屏 5 只）/ 火箭三类 DOM 对象，一个 30fps 物理循环统一驱动：风、朝指针聚拢、靠近时散开、彼此互斥；按住可抓起（临时移到 `#sky-drag` 层），松手带惯性并重新跟随；火箭每 1.8–3.6 秒发射、带尾迹粒子；星星与月亮常驻，只在 `data-sky=night` 时显示 | 减少动效时整层隐藏 |
| 宠物 | 常驻（公开页） | `flow.js` 用 `transform` 定位：默认宽屏在左侧留白、窄屏停靠顶栏；**按住可拖到屏幕任意位置**（拖动超过 5px 才算拖，轻点仍是打开卡片），位置存 `localStorage.pet.pos`（按比例存，缩放窗口后自动夹回可视区）；拖到顶部 52px 内或双击回原位；卡片与气泡会按宠物所在象限自动翻到下方/右对齐。点开是打卡/喂食卡片，Lv.3 起加围巾、Lv.5 起加头顶标记 | 减少动效时隐藏 |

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
2. **改完必须跑测试**：`.venv\Scripts\python.exe -m pytest -q`，115 个用例。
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

**逐页渲染检查**（不占端口，直接注入 session，两个角色 11 个页面各看一眼）

```bash
cd D:\workbuddy\studiobook && .venv\Scripts\python.exe smoke.py
```

登录页是统一入口（`/login?role=student|teacher`），老的 `/me/login`、`/admin/login` 会 302 过去；
所以脚本里**不要**用访问码 POST `/me/login` 去换 cookie，直接用 `SecureCookieSessionInterface()`
把 session 签出来最稳：

```python
from flask.sessions import SecureCookieSessionInterface
cookie = SecureCookieSessionInterface().get_signing_serializer(app).dumps(
    {"csrf": "t", "member_id": 1, "user_id": 1, "group_id": 1})     # 教师端换 admin / admin_id / admin_group
```

**登录态注入（Playwright，已装在 `.venv` 里）**

```python
import os, sqlite3
os.environ["STUDIOBOOK_DB"] = "D:/workbuddy/studiobook/studiobook.db"
from flask.sessions import SecureCookieSessionInterface
from studiobook.app import create_app
from playwright.sync_api import sync_playwright

app = create_app()
reg = sqlite3.connect("registry.db"); reg.row_factory = sqlite3.Row
admin = reg.execute("SELECT * FROM admins LIMIT 1").fetchone()

cookie = SecureCookieSessionInterface().get_signing_serializer(app).dumps(
    {"admin": True, "admin_id": admin["id"], "admin_group": admin["group_id"]})
# 学员端换成：{"csrf": "t", "member_id": 1, "user_id": 1, "group_id": 1}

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

1. **课表周视图键盘操作**：拖拽目前只能鼠标。可用「选中课程块 → 方向键移动 15 分钟 → Enter 保存」补齐。
2. **移动端排课**：`.tg` 在 <980px 会隐藏成 agenda 列表，拖拽在手机上没有入口，可考虑长按菜单「改时间/改时长」。
3. **教练课时费结算**：报表已有每位教练的带课数/人次/满座率（`report()["by_instructor"]`），
   加一张费率表就能算课时费，导出 CSV 给财务。
4. **报表图表导出**：已有柱状图与 CSV，可加 PNG/SVG 导出（纯前端 canvas 即可）。
5. **通知只走站内**：定时扫描已经补上（`_sweeper`），但外发只有 SMTP 一条路，短信/微信还没接。

---

## 12c. 2026-12-01 晚 修的一批毛病

| 问题 | 处理 |
|---|---|
| 套餐卡标题写着英文 "Credits added" | 那本来是 `credit_log` 的 reason 被当成了套餐名。`add_credits` 现在存空名字，`plan_name()` 模板函数按语言渲染「赠送课时」，`db.connect()` 里顺手把历史数据刷成空 |
| 编辑课程报错后，填的内容全没了 | 路由改成出错时**不跳转**，带着 `form` 重新渲染，模板用 `f.title if f else c.title` 回填；同时 flash 错误 |
| 中文首屏从黑体跳到圆体 | Google 的 93 个 unicode-range 切片合并成 `fonts/zcool-kuaile.woff2`（871KB，`fonttools` 转的），两个模板里 `preload` 它，一次请求赶在首屏前到 |
| 报表只有月视图 | `report_between(start, end)` 打底，`report_period('week'|'month'|'last_month')` 三种周期，导出 CSV 也支持 `?start=&end=`；对比文案改成「对比上一期」 |
| 课表打印不了 | `.print-only` 打印头 + `@media print` 隐藏侧栏/顶栏/天空/工具栏，课表页加「打印」按钮（`[data-print]`） |
| 审计只能看不能撤 | `audit_log` 加 `ref`/`amount` 两列；售卡与手工加课时记录 `ref` 指向那张卡，撤销 = 作废它。已撤销的条目不再显示按钮（查 `action='undo'` 且 `ref` 匹配） |
| 通知要等学员打开才生成 | `main()` 启动 `_sweeper` 守护线程（默认 30 分钟，`STUDIOBOOK_SWEEP_SECONDS` 可调，`STUDIOBOOK_NO_SWEEP=1` 关掉），遍历所有机构跑 `sweep_all()`。**只在 `main()` 里启动，`create_app` 不启**，所以测试不会多线程 |
| 每次打开学员页都写库 | `members.last_swept` 记住当天扫过没有，`portal()` 一天只扫一次；`sweep_all()` 不走这个限制 |
| 键盘用户要 Tab 过整个顶栏 | 两个基础模板加 `.skip-link`（第一个 Tab 就聚焦它），正文加 `id="main"` |

测试 111 → **115**（新增撤销的 4 个用例）。

**给陌生人用的一轮（2026-12-02）**：把仓库 clone 到空目录实测了一遍，修掉四处会绊人的地方。

- `start.bat` 原来硬编码 `.venv\Scripts\python.exe` 和 `TMPDIR=D:\workbuddy\...`，别人克隆下来双击直接报错。
  现在会自动挑一个 **≥3.10** 的 Python、建 `.venv`、装依赖再启动。注意 `py -3` 在开发机上指向 3.9，
  不能直接信，必须先验版本；`start-lan.bat` 退化成一行 `call start.bat lan`，局域网地址改用系统自带脚本取，
  不再依赖 `ipconfig` 的中文输出。
- 新增 `start.sh`（macOS/Linux，`./start.sh` 或 `./start.sh lan`）和 `requirements.txt`。
- README 的「First run」原来写「会创建 admin@local 并把密码写进 admin-password.txt」——**只在该文件已存在时才成立**。
  全新克隆是没有管理员的，正确入口是登录页的「New here? Create an institution」。已改正，并补了截图和配置项表。
- `pyproject.toml` 的 `package-data` 只有 `static/*`，**不递归**，`pip install .` 会漏掉 `static/fonts/`，
  字体 404。补了 `static/*/*`，并用 `pip wheel` 验证过 wheel 里确实有 3 个字体文件。

---

## 12d. 2026-12-02 晚：当软件用 + 局域网共享（v0.8.0）

目标：陌生人 clone 下来**双击就是一个软件**，同一 Wi-Fi 的学员用手机直接连。

**双击 → 独立窗口**（`studiobook/desktop.py`，`start.bat` / `start.sh` 都走它）

- 用 `werkzeug.serving.make_server(..., threaded=True)`，不用 `app.run`，一个进程能同时伺候全馆。
- 有 Edge/Chrome 就用 `--app=http://127.0.0.1:PORT/login --window-size=1280,900` 开一个**没有地址栏和标签页**的窗口；找不到就退回默认浏览器。`browser_exe()` 覆盖 Windows 三处安装路径、macOS 两个 .app、以及 PATH 里的 chrome/chromium。
- **第二次双击不会再起一个服务**：先 `GET /healthz`，返回 `{"app":"studiobook","lan":...,"port":...}` 且模式一致，就直接开窗口退出。`/healthz` 就是为此加的，别删。
- 端口被占会自动往后找。**坑**：Windows 上 werkzeug 的 socket 带 `SO_REUSEADDR`，第二个进程能成功 bind `0.0.0.0:5000`（而前一个在 `127.0.0.1:5000`），请求全被前一个接走，表现为「启动了但没反应」。所以 `port_free()` 必须先用 `connect_ex("127.0.0.1", port)` 探活，再试 bind；`bind_server()` 里还有一层 bind 失败重试。
- 控制台只输出 ASCII（中文 Windows 控制台是 cp936，打中文会炸），并且 `flush=True`，否则管道/重定向时横幅不出现。

**局域网**

- `netinfo.py`：`primary_ip()` 用 UDP `connect(("10.255.255.255",1))` 取默认路由地址（不发包）。`lan_ips()` 会按 `_rank()` 排序：`192.168` > `10.` > `172.16-31` > 其它 > `100.64/10` > `198.18/15`。开发机开着代理时默认路由是 `198.18.0.1`（Clash TUN），不排序就会把学员指到一个他们根本连不上的地址。
- `allow-lan.bat`：一次 UAC，`netsh advfirewall firewall add rule ... program=".venv\Scripts\python.exe" profile=private`。按**程序**而不是按端口，换端口不用重新加规则；`start.bat` 在 LAN 模式启动前检查规则是否存在，缺了才提权，不会每次都弹 UAC。
- 设置页的「学员页面」卡片在 LAN 模式显示二维码 + 地址 + 班级码；只在本机模式时显示一句「双击 start-lan.bat」，并链接到 `/admin/share`（大字二维码 + 打印，贴前台用）。
- 二维码用 `segno`（新增依赖，纯 Python），`qr_svg()` 输出**白底黑码**的 inline SVG——深色主题下透明底会扫不出来，别改成跟随主题色。
- **坑**：卡片标题 `h2` 全局 `text-transform: uppercase`，地址放进去会变成 `HTTP://10.15.10.47:5000/LOGIN`。`.shareaddr` 里显式 `text-transform:none`。

**桌面快捷方式**：`make-shortcut.bat` 用 WScript.Shell 建 `.lnk`，图标是 `studiobook/static/icon.ico`（PIL 从 `icon-512.png` 生成 16/24/32/48/64/128/256 七个尺寸，提交进仓库，运行时不需要 PIL）。

**第一次上手**（`app.py` 的 `claimable_group()` + `/login` 重定向）

- 全新安装没有管理员，以前点「老师」会看到一个登不进去的表单。现在 `GET /login?role=teacher`
  在 `registry.admin_count() == 0` 时直接 302 到 `/org/new`；桌面启动器打开的也是 `?role=teacher`。
- 更隐蔽的问题：`create_app` 首次会把 `studiobook.db` 收编成 1 号机构（名字叫 "Studio"），
  于是「创建机构」又建了第二个，第一天就有两个空工作室。现在 `claimable_group()` 在
  「只有 1 个机构 + 没管理员 + classes/members/purchases 都为空」时**复用并改名**这个机构。
  一旦有数据或有管理员就不再复用（第二家机构仍然是新建）。
- 后台首页在 `class_total == 0` 时显示「三步开张」清单（方案 → 排课 → 二维码），排了第一节课自动消失。
- `开始使用.bat` 是唯一需要双击的文件：先 `make-shortcut.bat --quiet` 建桌面图标（指向
  `start-lan.bat`，因为默认要能连手机），再 `call start-lan.bat`。`start.bat` 里加
  `STUDIOBOOK_NO_FIREWALL=1` 可以跳过提权（测试/CI 用）。

**新增文件**：`studiobook/desktop.py`、`studiobook/netinfo.py`、`templates/admin_share.html`、`static/icon.ico`、`开始使用.bat`、`allow-lan.bat`、`make-shortcut.bat`、`快速开始.md`（给老板看的中文三步上手）、`tests/test_share.py`、`tests/test_onboarding.py`。

测试 115 → **130**（`test_share.py`：地址过滤与排序、端口探活、`/healthz`、本机/LAN 两种设置页、`/admin/share` 需登录；`test_onboarding.py`：首登跳转、空机构复用、第二家机构仍新建、清单出现与消失）。

---

## 12e. 2026-12-03 凌晨：照着成熟预约工具补的两个时刻（v0.9.0）

思路：学员「决定要不要点」和前台「开门对名单」这两个时刻最容易出错，其他都是锦上添花。
测试 130 → **151**。

**排课防错**

- `core._conflict(starts_at, duration, instructor, exclude_id)`：同一天、同教练（`lower(trim())`），
  区间 `[start, end)` 相交才算冲突；**背靠背不算**（前一节 09:00–10:00，后一节 10:00 开始）。
- 三个入口都接：`add_class`、`add_series`（先算完所有日期再插，避免插一半）、`update_class`（`exclude_id` 排除自己）。
  错误码 `e_conflict`，带 `coach/title/when` 三个占位符，提示里能直接看到撞的是哪节课。
- `core.copy_week(week)`：复制「上一周」到给定周，重复的（同时间+同标题+同教练）和冲突的都跳过，
  返回 `{created, skipped}`，**跑两次不会翻倍**。按钮放在课表页日期下方，用 `.linky` 文字按钮，
  不要塞进右上工具栏——那里已经有 2 个下拉 + 翻周 + 打印 + 新增，1360px 下会挤出横向滚动。

**学员端：点之前就知道代价**

- `core.preview_charge(member_id, day)` 复用 `_pick_purchase`（会员优先，其次最快到期的包），
  `portal()` 里按「天」缓存一次，课程卡显示「扣「10次卡」· 剩 3 次」；没课时按钮 `disabled` + 提示。
- `portal()` 给课程和预约都加了 `hours_left`，我的预约显示「还可取消 · 剩 16 小时」/「剩 2 天」/「已过取消时间」。
- `next_class`：首页顶部「下一节 · 今天 18:30」横条，点进我的预约。
- `/me/booking/<id>.ics`：单事件日历。**故意用浮动本地时间**（不写 TZID），手机和桌面日历都能直接认；
  `LOCATION` 用新增的 `studio_address` 设置。别人家的 booking id 返回 404（`booking_calendar` 带 member_id 校验）。

**前台与工程**

- 仪表盘 `pending_checkin`（已开始、还有 `booked` 的课）/`waiting_today`/`expiring_today` 三个数字，
  做成胶囊链接；都为 0 时整行不渲染。
- `/admin/classes/<id>/sheet`：签到表，姓名/电话/勾选列，空行补到容量，底部候补名单。`class_detail` 因此多取了 `m.phone`。
- 8 个索引。**坑**：索引必须放在 `NEW_COLUMNS` 的 `ALTER TABLE` **之后**（`db.INDEXES` + `executescript`），
  放进 `TABLES` 会因为 `classes.series_id` 还不存在而让所有新库建表失败（一次 122 个测试全红）。
- `error.html` + 404/500 handler。
- 前端：`data-copy`（分享页复制地址）、登录记住上次邮箱、`form.is-busy` 防重复提交。
  **坑**：防重复必须在 `data-async` 的 submit handler **之前**注册，否则第二次点击已经发出请求；
  也**不能**在提交时 `disabled` 按钮——按钮的 `name/value`（`do=book`）会从 payload 里消失。
- i18n 新增 28 个键，并加了「占位符三语一致」和「没有空值」两个测试（`tests/test_improvements.py`）。

---

## 12f. 2026-12-03 早：收款码与提醒外发（v0.10.0）

真实工作室不接商户 API：他们用**自己的微信/支付宝收款码**。所以这里不做支付，只做
「出示收款码 → 学员说已付 → 前台确认 → 课时到账」。测试 151 → **168**。

**收款（`payment_requests` 表）**

- `request_payment(member_id, plan_id)`：同一会员同一套餐**只能有一笔 pending**（`e_pay_pending`），
  防止手抖连点；金额取 `plans.price`。
- `confirm_payment(id, actor)` 内部直接调 `sell_plan(..., method='transfer', note='online #id')`，
  所以课时、有效期、变更记录、撤销全部沿用原有逻辑，没有第二套记账。
- `reject_payment(id, actor, reason)` 把 reason 写进 `note`，后台历史里能看见为什么拒。
- 收款码上传：`POST /admin/pay-qr`（multipart），**只信 magic bytes 不信 Content-Type**
  （PNG/JPEG/WEBP），上限 512KB，存成 `pay-qr.<ext>` 放在数据库同目录，用 `/pay-qr` 提供。
  **公开路由是故意的**：学员扫码时图片请求要能拿到；文件名由服务端生成，不接受用户输入路径。
- 学员入口在「我的」页的「购买课时」区块 → `/me/buy/<plan_id>` → 「我已付款」。
  没上传收款码时页面直说「到前台付款」，按钮照样可用（前台代收也走同一张表？不，前台代收直接售卡）。

**提醒外发（`notices.sent_at`）**

- 站内铃铛只有人打开才看得到；`deliver_outbox()` 把没发过的通知补发出去：
  `STUDIOBOOK_SMTP_HOST` 发邮件、`STUDIOBOOK_WEBHOOK_URL` 发 POST。
- **webhook 优先读设置**（`settings.notify_webhook` / `notify_kind`，设置页里填，带「发送测试」），
  环境变量只是兜底——老板不会去改环境变量。`save_webhook()` 校验必须 http(s) 开头。
- `STUDIOBOOK_WEBHOOK_KIND=wecom` 时改发企业微信群机器人的 `{"msgtype":"text",...}` 结构，
  这样企业微信/钉钉/飞书/短信网关都能接，不用装任何 SDK。
- **没配置任何通道时直接返回，不标记 sent**：先攒着，等配好再发（最多回溯 3 天）。
- 每次 `sweep_all()` 末尾调用，单次最多 20 条、超时 4 秒，失败不抛异常——扫库线程不能被一个坏 webhook 拖死。
- 文案走 i18n（`mail_*` 键），语言用 `STUDIOBOOK_OUTBOX_LANG`（默认 zh-Hans），
  因为通知是后台发的，没有请求上下文可以猜语言。

**踩的坑**：`portal.py` 里插入新路由时把 `@app.get(...)` 和 `@member_page` 挤到同一行，
启动时 `TypeError: unsupported operand type(s) for @`，112 个测试全红。改装饰器时看 diff。

---

## 12g. 2026-12-03 上午：一个 500 的复盘（v0.10.1）

**现象**：用户浏览器在 `127.0.0.1:5000/admin/schedule` 看到 Flask 默认的 500 页，
其他页面正常，用当前代码 + 同一个库在别的端口跑却是 200。

**根因**：5000 上的进程是 **2026-12-01 17:25 启动的**（`CreationDate` 查出来的），
内存里还是 v0.7 的代码。`git pull` 只换磁盘上的模板，不换已加载的模块；那个进程第一次
渲染 `admin_schedule.html` 时读到的是**新模板**，里面 `url_for('admin_copy_week')` 在老代码里
没有对应路由 → `BuildError` → 500。所以「昨天还好好的」是错觉，是版本混用。

**处理**：杀掉 12-01 的两个 `studiobook.app` 进程，用新代码在 5000 重启；六个后台页面全部 200。

**顺手加的三道保险**（这才是这次真正的代码改动）：

1. `/healthz` 增加 `version` 字段，能一眼看出在跑哪个版本。
2. 桌面启动器发现「已经有一个 StudioBook 在跑」但版本不同时，明确提示
   `That copy is version X, this folder is Y. Close its window and start again.`；
   端口被别的东西（多半是旧窗口）占着时也会说明，而不是默默换端口。
3. 500 页面不再只给一句英文：把完整堆栈写进数据库同目录的 `error.log`，页面上写明文件名，
   并提示「最常见的原因是还在跑旧版本」。**坑**：`errorhandler(500)` 拿到的是
   `InternalServerError` 包装，真堆栈在 `error.original_exception` 上，直接 `format_exception(error)`
   只会记下一行 500。

测试 172 → **173**（崩溃写日志、`/healthz` 带版本）。

---

## 12h. 2026-12-03 下午：能长期用下去（v0.11.0）

三件事决定这软件能不能在工作室里活过三个月：**数据丢了能不能找回**、**换系统时人能不能搬进来**、
**老板不在电脑前时知不知道有事**。测试 173 → **190**。

**每日快照（`studiobook/backup.py`，纯函数，不依赖 Flask）**

- `ensure_snapshot(db_path, dir, code, day, keep=14)`：当天没有就拷一份，有就直接返回 None（幂等）；
  用 sqlite 的 `backup()` API 而不是 `cp`，复制过程中有人在写也不会拿到半截文件。
- 命名 `{join_code}-{YYYY-MM-DD}.db`，按名字排序即按日期排序；`prune()` 只留最新 14 份。
- 由 `_sweeper` 的循环顺带做（30 分钟一轮，第一次在启动后几秒内），**包在 try/except 里**：
  磁盘满了也不能把提醒停掉。
- 下载路由 `/admin/backup/<name>` 先核对「这个名字在本机构的快照列表里」，再 `send_from_directory`，
  否则就是任意文件读取。**别改成直接拼路径。**

**CSV 导入（`studiobook/csvimport.py` + 两步页面）**

- 解析独立成纯函数：认中英文表头（姓名/邮箱/电话/备注 与 name/email/phone/notes），
  没表头就按位置；分隔符自动识别 `,` `;` `\t`；去 BOM（`utf-8-sig`）。
- 两步：先 `POST /admin/members/import` 只解析 + 预览（写 `DATA_DIR/import-pending.csv`），
  确认后才 `POST /admin/members/import/confirm` 真正建人，完了删掉临时文件。
- 重复邮箱（文件内 / 库里已有）跳过并计数；缺姓名、邮箱格式不对按行号报出来，不猜。
- 上限 1MB；`add_member` 的返回值决定成功数，所以并发/异常不会算成成功。

**收款推送到手机**

- `request_payment()` 末尾 `_notify_payment()`：**daemon 线程**发 webhook，学员页面不等群机器人。
- 文案 `notify_pay_text`，和提醒共用 `webhook_config()`（设置页优先，环境变量兜底）。

**状态行**：设置页读 `__version__`、`studio.db_size()`（`PRAGMA database_list` 拿路径）、
webhook 是否配置、`error.log` 最后一条的时间戳。

--- 

## 12i. 2026-12-03 下午：一键恢复（v0.12.0）

备份能下载但不能恢复，等于只做了一半。测试 190 → **196**。

- `core.restore_snapshot(path)`：**不换文件**，用 `source.backup(self.db)` 把快照页写进正在使用的连接，
  否则进程里那个连接还指着旧 inode，恢复完页面还是老数据。
- 恢复后必须 `ensure_schema()`：三个月前的快照没有后来加的列/表。为此把 `connect()` 里的建表迁移
  抽成 `db.ensure_schema(conn)`，connect 和 restore 共用。
- 恢复前 `backup.safety_copy()` 先存一份当前数据到 `backups/safety/`（保留 5 份，**不混进每日列表**，
  否则列表里会出现 `before-restore-...` 这种排序怪名字）。
- 路由 `POST /admin/backup/<name>/restore` 仍然先核对名字属于本机构；恢复写一条 `restore` 审计。
- 恢复会覆盖「别人刚约的课」，所以按钮用 danger 样式 + 二次确认，确认文案写明「会先另存当前数据」。

--- 

## 12j. 2026-12-24 晚：改期、取消、换课（v0.13.0）

排好课以后，时间还是会变。这一版把「变」的三种情况都补齐。测试 196 → **213**。

- `move_class` 以前**没有冲突检查**、也**不通知学员**（只有 add/update 有冲突检查）。
  现在同教练重叠返回 `e_conflict`，并给每个已预约的人写 `moved` 通知（带旧时间/新时间）。
- `_drop_soon_notices(booking_ids)`：改期/取消/换课时删掉旧的 `soon` 提醒——否则学员会同时收到
  「明天 18:30」和「改到周六 10:00」两条自相矛盾的通知。`notices` 的 ref 就是 booking_id，按它删。
- `cancel_class` 给每位被退课时的学员写 `cancelled` 通知；`cancel_series(series_id)` 循环调用它，
  只取消 `starts_at >= now` 的剩余场次。
- `reschedule(booking_id, member_id, target)`：**直接改 bookings.class_id**，不走「先退再扣」——
  那样可能退完扣不回去（包过期、位置被抢），学员两头落空。改完调用 `_promote(old)` 把空位让给候补。
  截止时间、已满、已约过、已开始、超出可约天数，全部沿用 `book()`/`cancel()` 的同一套判断。
- `reschedule_options()`：同 `type_id`（没类型就同标题）、未来、有空位、自己没约过的课。
- **修一个真 bug**：`translate(lang, code)` 不带参数，遇到 `e_late/e_conflict/e_window` 这种带
  `{hours}`/`{coach}` 的文案会 `KeyError` → 500。拖拽冲突、候补取消晚到都会踩到。
  统一改成 `web.error_text(lang, payload)`：先 `translate(code, **payload)`，缺参数就退回英文 `error`。
  6 处调用点全部替换。

--- 

## 12k. 2026-12-24 深夜：课后评价、月报、候补截止、动效第二版（v0.14.0）

测试 213 → **226**。

- **评价**（`feedback` 表，unique(member_id, class_id)）：只有 `attended` 才能评，1–5 星 + 备注，
  再评是覆盖不是新增（`ON CONFLICT ... DO UPDATE`）。`class_detail` 带 `avg/count/items`；
  学员端「过去的课程」显示星星或「评价」按钮，`portal()` 里给 `my_feedback` 映射。
- **月报**（`monthly_digest` / `send_monthly_digest`）：`sweep_all` 末尾判断 `digest_sent != 上月`，
  且上个月 `classes` 或 `sales_count` 不为 0 才发（空月份直接标记已发，避免每月一条空消息）。
  设置键 `digest_sent`；报表页「发到群里」可手动补发。**注意**：`_set_setting` 是新增的小工具。
- **候补截止**（`promote_cutoff_hours`，0–24）：`_promote` 开头按开课剩余小时数判断，小于阈值直接返回 []。
  走 `save_settings(..., promote_cutoff=...)`，老调用方不传就保持原值。
- **动效**：`view-transition-name` 给 `.side/.content/.narrow/.top/[data-swap]`，跨页时侧栏不动、内容位移；
  `swapRegion` 用 `document.startViewTransition` 替换 DOM（不支持/减动效时退回 `.swap-in`）；
  对话框 backdrop 淡入；toast 用带回弹的 `cubic-bezier(.2,1.25,.32,1)`；星星控件 hover 抬起、选中弹一下。
  原来已有的 `.reveal` 滚动显现、KPI 数字滚动、光标聚光都在，别重复加。

--- 

## 12l. 2026-12-26：评分进报表、历史按月、圆角（v0.15.0）

测试 226 → **228**。

- `report_between` 增加 `rating` / `rating_count`，`by_instructor` 每行带 `rating` / `rating_count`
  （按 `c.instructor` 聚合 feedback）；报表「按老师」表加「评分」列，没有评价显示 —。
- `monthly_digest` 在有评分时追加一行 `digest_rating`。
- `portal()` 增加 `history_months`（按 `starts_at[:7]` 分组，上限 40 条），`me_bookings` 按月渲染 `.hist-month`。
- 圆角：`--radius: 2px` → `12px`，新增 `--radius-sm: 8px`、`--radius-pill: 999px`；
  `.pill` 改胶囊、`.seg a` 用 `calc(var(--radius) - 4px)`、`.tg-ev`/`.drop-mark` 7px、`.toast`/`.palette-box` 用 `var(--radius)`。
  卡片/输入框/按钮本来就引用 `var(--radius)`，所以只改 token 就整体变圆。

--- 

## 12m. 2026-12-26 下午：节日自动装饰（v0.16.0）

测试 228 → **238**。

- `studiobook/festivals.py`：13 个节日（9 个公历 + 4 个农历）。农历用 2024–2036 的查表
  （春节/元宵/端午/中秋），不引库、不联网。每个节日有「提前/延后」窗口；窗口重叠时当天优先、
  其次窗口短的胜出。
- `templates/_festival.html`：一套 Jinja 宏（灯笼、雪人、玉狮、玉兔、汤圆、粽子、龙舟、南瓜、
  蝙蝠、圣诞树、气球、爱心、烟花、花、飘落粒子），按 `festival` 变量分支输出到 `#festival`。
- 样式：`#festival` 固定层 `z-index:-1`，不拦点击；`body.public` 里灯笼下移 58px 避开顶栏、
  有 `.tabbar` 的会员页把站立的角色抬高 74px（`:has(.tabbar)`）；`body.admin` 在宽屏隐藏左侧
  装饰（会被侧栏挡住）；手机隐藏次要灯笼；打印和 `prefers-reduced-motion` 下不显示。
- 开关：`settings.festival_decor`（默认 1），设置页复选框，`save_settings(..., festival_decor=)`。
- **踩的坑**：① Jinja 里 `.55` 不是合法字面量，必须写 `0.55`；② 宏里的 `left` 参数传了 `'88%'`
  而宏自己又拼了 `%`，出现 `left:88%%`；③ 灯笼 SVG 没写 `width/height`，绝对定位的 span 宽高为 0
  导致完全看不见（其他角色都写了尺寸）。

--- 

## 12b. 2026-12-01 加的功能（都带测试，见 `tests/test_features.py`）

| 功能 | 入口 | 关键实现 |
|---|---|---|
| 课程就地编辑 | `/admin/classes/<id>` 右侧「编辑这节课」 | `core.update_class()`，用 `KEEP` 哨兵区分「不改」和「改成空」；**调高座位会自动从候补补人**；容量不能低于已报名数 |
| 批量标未到场 | 课程详情名单下方（仅课程已开始且有未点名的人） | `core.mark_rest_no_show()`，幂等 |
| 签到码可用 | 前台签到台输入框 | 行上本来就有 `data-code`，这次补了「去掉横线也能匹配」+ 纯数字按 booking id 精确匹配 |
| 候补位次 | 学员课表 / 我的预约 | `portal()` 里用 `COUNT(*) WHERE o.id <= w.id` 算位置，`wait_pos` / `wait_total`；第 1 位显示「下一个就是你」 |
| 出勤统计 | 我的 → 我的出勤 | `core.attendance_stats()`：到店次数、最常上的课、上次到店、爽约次数 |
| 课时到期提醒 | 学员首页顶部横条 + 水箱卡片小字 | `portal()` 给 plans 加 `days_left` / `expiring_soon`，阈值 `expiry_notice_days`（默认 14 天，存 settings） |
| 变更记录 | 后台侧栏「变更记录」`/admin/audit` | 新表 `audit_log`；`studio.set_actor()` 由 `admin_page` / `member_page` 每请求设置，`core.audit()` 写入。已覆盖售卡、作废、加课时、取消预约、取消课程、移动/编辑课程、点名 |
| 站内通知 | 学员顶栏铃铛 → `/me/notices` | 新表 `notices`（`UNIQUE(member_id, kind, ref, extra)` 天然去重）；补位在 `_promote` 里发，开课/到期在 `portal()` 里惰性扫（`_sweep_notices`）。补位同时可发邮件——**只有设了 `STUDIOBOOK_SMTP_HOST` 才会真发**，否则静默跳过 |

⚠️ 通知是**惰性生成**的：没人打开页面就不会有新通知。真要主动推送，得加定时任务（见第 4 条）。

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

- [ ] `pytest -q` 是 115 passed
- [ ] 双击 `start.bat` 能打开登录页，`admin@local / studio2026` 能进后台
- [ ] 改一行 `app.css` 刷新能看到变化；改一行模板**重启后**才看到变化
- [ ] 学员端 `chensy@example.com` 能进课表，点日期不刷新页面
- [ ] 后台课表能拖动课程块、能拖底边改时长、能看到 `● LIVE`
- [ ] `Ctrl+K` 能呼出命令面板
- [ ] 知道 `*.db` 不入库、删预约不退课时、i18n 三语必须齐

有疑问先看 `README.md` 和本文第 9 节；再不行就 `git log -p` 看最近一次改动。
