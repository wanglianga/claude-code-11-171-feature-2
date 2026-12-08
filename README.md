# 兴趣社区讨论与跨社区分享应用（共享稿成稿关系 + 个人屏蔽阅读投影）

一个完整的全栈演示系统：成员申请加入社区、经社区主批准后发帖，值班审核员按本社区**明示规则**先审再公开；
作者可修改、撤回本人内容；跨社区分享严格隔离讨论、回复、引用、搜索、通知与举报可见性。

在 0-1 交付之上，本批次新增**个人屏蔽与讨论阅读投影**：屏蔽由当前成员确认、只影响本人新请求的内容与提醒；
服务端按统一的**无正文占位契约（placeholder）**把被屏蔽者的节点、引用原文、搜索摘要从响应中移除，
并贯穿讨论树、主题帖、搜索、引用、提醒与未读数；版务岗位视图仍按授权看必要原文、办结未办举报。

- **前端**：React 18 + TypeScript + Vite（纯函数组件 + Hooks，无 UI 框架依赖）
- **后端**：FastAPI + SQLAlchemy 2 + Pydantic 2（自带 OpenAPI/Swagger：`/docs`）
- **持久化**：SQLite（单文件，命名卷持久化；新表/新列启动时自动建表与 additive 迁移）
- **时间**：可手动推进的**逻辑日历**（整数日），不使用真实时间戳，不预填更新时间
- **数据**：全部为虚构账号、虚构内容；不接任何社交平台，不做自动内容识别

## 一、成稿关系的选择（题目允许二选一，本系统实现第一种）

题目允许两种结构，本系统实现并完整交付 **A. 共享稿（多个社区共用一份作者正文）**：

| 维度 | 本系统实现（共享稿） |
| --- | --- |
| 作者正文 | 多个社区共用同一份来源稿（`Post` + 不可变 `PostVersion`），作者只改这一份 |
| 各区讨论 | 每个社区一条 `Share`，讨论回复、审核记录彼此独立，绝不合并 |
| 新版本生效 | **新正文须所有在区（ACTIVE）社区都批准才共同替换**；慢社区拖住其他处 |
| 对外承诺 | 任意时刻只有一个“当前承诺版本”= 所有在区社区已批准版本号的最小值 |
| 每区新文 | 始终先审后公开；批准永远钉住提交时的不可变文本快照，**批准不跨区通用** |
| 旧文确认有误 | 立即停止错文作为现行指引、改挂“待更正说明”，不为等审批继续展示错内容，也不自动猜地址 |
| 撤回/删源 | 撤回只停本人在该区的公开内容并保留合法回复占位；删来源不静默删他区已获准内容，转为只读快照并标明来源状态 |

## 二、个人屏蔽与讨论阅读投影（本批次新增，唯一契约：无正文占位）

题目允许两种阅读契约，本系统**只实现并贯穿一种：`placeholder`（无正文占位）**，
不在请求间切换、不提供第二种模式、也不把“是否屏蔽”当作开发分支选择。

### 2.1 契约语义（以题面八节点样例为准）

样例八节点：**A** 主帖；**B1** 回 A；**C** 回 B1；**D** 回 A；**B2**（B 再回 D）；**E** 回 B2；
**F** 回 A；**G** 回 F。读者 R 只屏蔽 B：

- 占位契约下，R 仍取得 **6 条非 B 正文**（A、C、D、E、F、G）与 **2 个无内容占位节点**（B1、B2）。
  相比“整支隐藏”（会连 C/E 的合法后续一起消失，只剩 A/D/F/G 4 条正文），占位契约保住了 C/E 的有用解释，
  代价是 B1→C、B2→E 两处语境断裂——占位节点明确标注“你已屏蔽某成员，正文已在服务端隐藏，位置保留”。
- 投影在**服务端**完成：被屏蔽节点的 `body=null`、`node_kind="blocked_placeholder"`，其自身携带的引用不下发；
  C/E 自写部分照常返回，但 C/E 回复中引用 B 旧文的 `QuoteView` 变为
  `blocked_by_viewer=true, body=null` 的**不可展开占位**（带原因提示），不会用系统注释或其他文本反向拼出 B。
- 验证方式是“实际账号访问树与接口 + 扫描**原始响应文本**中的独有正文标记”：
  `verify_blocks.py` 用每节点唯一标记（如 `ZB8_B1_BODY_1111`）断言 R 的树/帖/搜索/通知/社区列表/成员
  全部原始响应都不含 B 的标记，而未屏蔽者（F）与 B 本人仍能看到完好数据——证明不是“把 8 条正文全送出再前端折叠”。

### 2.2 贯穿所有读取路径

| 路径 | 投影行为 |
| --- | --- |
| 讨论树 `GET /api/shares/{id}/replies` | 返回带 `parent_id/depth/node_kind` 的扁平整树；被屏蔽作者的 active 回复输出占位节点（保留真实 id 供举报/定位），其余节点按树深度缩进渲染 |
| 主题帖 `GET /api/shares/{id}`、社区帖列表、`GET /api/posts/{id}` | 屏蔽主帖作者时标题/正文在服务端移除，`display_mode="blocked_author"` + 占位说明；其下其他人回复照常 |
| 引用 `ReplyQuote` | 读取时按读者的社区权限 **AND** 屏蔽名单双重判定；被屏蔽来源的引用快照只给不可展开占位 |
| 搜索 `POST /api/search` | 被屏蔽作者的帖子/回复整体不产生命中与摘要；非屏蔽作者自写正文（含间接提及）不受影响 |
| 提醒 | 屏蔽生效后，B 新发回复不再为屏蔽者**生成** `reply_new` 通知（生成侧抑制）；屏蔽前历史通知保留，列表项带 `content_available/unavailable_reason/share_id` |
| 未读数 `GET /api/notifications/unread-summary` | `unread_visible` 只数当前可取未读；另有 `unread_hidden_blocked/access/gone` 分类与中文原因；顶栏角标只显示可取数 |
| 屏蔽管理 `GET/POST /api/blocks`、`POST /api/blocks/{uid}/unblock`、`DELETE /api/blocks/{uid}` | 名单仅本人可见；屏蔽幂等；禁止屏蔽自己（400）；解除即删行 |

### 2.3 三条边界各自保持含义

1. **个人阅读边界**：屏蔽只作用于 blocker 本人的新请求；不删帖、不删回复、不改任何人的社区资格；
   屏蔽关系不向被屏蔽者公开（B 查自己的 `/api/blocks` 永远为空，成员表中他人行的 `blocked_by_me` 只反映查看者自己）；
   解除屏蔽**不通知 B**，之后按当前成员资格与帖子/回复治理状态实时重建可读范围，节点原始逻辑日不改写。
2. **社区全体治理**：版务移除（`reply.removed`）、分享停用/撤回/源删/待更正等对所有普通成员继续生效；
   个人解除屏蔽**不恢复**被社区正式下架的 B2 之类内容（验证脚本场景 4/8 专门断言）。
3. **版务审核责任**：`GET /api/communities/{cid}/reports` 对在岗版务附加 `target_view`（被举报对象的完整必要原文），
   **不应用处理者的个人屏蔽**；版务即使本人也屏蔽了作者，仍能看到原文、移除回复、办结未办举报
   （`verify_blocks.py` 场景 3：mod8 屏蔽 B 后仍读到 B1 原文并结案举报）。讨论页作为“阅读视图”对版务本人的屏蔽照常投影，
   两个含义互不混淆。

### 2.4 本批次演示场景（均由 `verify_blocks.py` 以真实登录令牌走 HTTP 全栈复现）

1. **八节点样例**：R 屏蔽 B → 2 占位 + 6 非 B 正文，原始流量零 B 标记，C/E 引用为不可展开占位。
2. **屏蔽主帖作者**：R2 屏蔽 A2 → 帖/列表/详情标题正文全部投影为占位，C2 回复仍可读；解除后完整恢复。
3. **双向屏蔽**：X↔Y 互屏蔽 → 双方各自只见对方占位、搜索零命中，且不被剥夺社区发言资格。
4. **屏蔽与发回复同刻**：分别验证“B 先发回复→R 再屏蔽”（历史通知投影为不可开、未读口径 0 可取+1 隐藏带原因）
   与“R 先屏蔽→B 再发”（新通知行根本不生成、新回复以占位下发）；屏蔽期间 R 本人仍可发帖/举报。
5. **作者编辑引用**：C5 编辑本人回复正文并把引用改挂到 B2（重新冻结快照）；R 视角编辑后自写正文可见、引用仍占位；
   C5 本人视角引用快照完整；非作者编辑返回 403。
6. **被移出社区后解除屏蔽**：版务撤销 B6 资格 → B6 立即 403；R6 解除屏蔽后，B6 依法保留的回复重新可读；
   B6 只收到撤资格通知，收不到任何“解除屏蔽”通知。
7. **治理不被个人屏蔽绕过**：版务移除 B2 后 R 解除屏蔽，B2 仍为 removed 无正文；版务举报视图原文完整、未办举报可结案。

前端对应入口：顶栏“屏蔽管理”页（名单/按 ID 屏蔽/解除与契约说明）；帖子讨论树每个回复的“屏蔽此人/解除屏蔽”、
占位节点上的“举报/解除屏蔽”；社区“成员与申请”表新增“我的屏蔽”列；通知页投影标注与未读原因；
举报版务页展示“版务必要原文”与“按举报移除回复”；顶栏通知角标为可取未读数。

## 三、一键启动（Docker，推荐）

```bash
cd /workspace/171-feature-2
docker compose up --build        # 首次构建并启动，浏览器打开 http://localhost:8000
```

- 容器入口 `backend/entrypoint.sh`：首次启动自动播种虚构数据（逻辑日第 1 日，13 个种子账号、4 个社区）；数据库已存在则保留演示进度。
- 重置演示：`docker compose down -v && docker compose up --build`
- SQLite 数据位于命名卷 `app-data`（容器内 `/app/data/app.db`）。
- 同一容器同时提供 API 与前端页面；FastAPI 自带交互式文档：`http://localhost:8000/docs`。

> 说明：本验证容器内**没有 Docker 二进制**，无法在此实际执行镜像构建；Dockerfile/compose 按多阶段规范编写
> （Node 22 构建前端 → Python 3.12-slim 运行，依赖与本地验证所用版本一致），入口脚本通过 `sh -n` 语法检查。
> 镜像内前端构建等价于下文实际执行过的 `npm run build`（同一 `package.json`/锁文件与 Node 22）。

## 四、本地开发启动（无需 Docker）

要求使用仓库约定的运行时（Python 3.12.10、Node 22.14.0；PATH 已指向固定入口）。

```bash
# 1) 后端（在仓库根创建项目内 venv）
cd /workspace/171-feature-2
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r backend/requirements.txt
cd backend
../.venv/bin/python seed_data.py                 # 初始化 SQLite 到第 1 日基线（会重建 backend/data/app.db）
STATIC_DIR=../frontend/dist ../.venv/bin/python -m uvicorn app.main:app --port 8000

# 2) 前端（另开终端，热更新）
cd /workspace/171-feature-2/frontend
/opt/node-22/bin/npm install --registry=https://registry.npmmirror.com
/opt/node-22/bin/npm run dev                     # http://localhost:5173 ，/api 代理到 8000
```

也可只构建前端后由后端统一托管：`npm run build` 后用上面的 `STATIC_DIR` 方式访问 `http://localhost:8000`
（本次交付已实际构建出 `frontend/dist` 并由 uvicorn 托管验证）。

## 五、测试账号（全部虚构，密码统一 `pass1234`）

### 5.1 0-1 种子账号（`seed_data.py`，逻辑日第 1 日基线，Docker 首启自动播种）

| 账号 | 身份 | 资格 |
| --- | --- | --- |
| `alice` | 林安安，活动作者 | 甲、乙、丙成员（**不是**丁区成员） |
| `modjia` / `modyi` / `modbing` / `modding` | 甲/乙/丙/丁 社区主兼审核员 | 各自社区 |
| `karen` | 甲区审核员 | 甲（可演示授岗/撤岗） |
| `ella` | 乙区审核员 | 乙 |
| `frank` | 房克明 | 甲 + 乙成员 |
| `gina` | 金娜 | 乙成员 |
| `henry` | 韩磊 | 丙成员 |
| `ivan` | 艾文 | 甲 + **丁（私密）**成员 |
| `dana` | 达娜 | 丁区成员 |
| `admin` | 平台管理员 | 全局审计 |

种子基线（第 1 日）：同一作者 `alice` 的 **100 字活动说明**（含错误地址“旧街十七号”）已在甲、乙、丙三社区分别审批公开；
丁区有一条私密书单帖；另有拼车征集帖（用于源稿删除）与甲区版务值班帖（用于本人帖举报回避）。

### 5.2 屏蔽投影验证脚本自建账号

`backend/verify_blocks.py` 每次先重建种子库，再在同一库内创建八节点样例与各场景账号，
密码同样为 `pass1234`，例如 `blk8_reader`（读者 R）、`blk8_a`/`blk8_b`/`blk8_c`/…/`blk8_g`、
`blk8_mod`、`blk2_r2`/`blk2_a2`、`blkx_x`/`blky_y`、`blk6_r6`/`blk6_b6`/`blk6_mod` 等；
脚本结束后这些账号与样例数据留在 `backend/data/app.db`（该目录与 `*.db` 均被 `.gitignore` 忽略，
运行任何 verify 脚本都会自行重建基线，不影响 Docker 首启播种）。

## 六、题目演示场景的页面操作路径

顶栏可随时“推进 1 日 / 2 日”。建议按下列顺序切换账号复现 0-1 主时间线：

1. **新稿未齐而旧地址已知错误（样例主时间线）**：登录 `alice` → 我的共享稿 → 《周六手作聚会活动说明》→
   改稿正文为“新园路八号”，勾选“旧版本已确认有误”并填说明 → 提交；`frank/gina/henry` 立即只见待更正说明；
   甲、丙审核员第 1 日批准，乙不处理 → 对外承诺停在 v1；推进到第 3 日乙批准 → 三处共同替换为 v2。
2. **乙拒批**：`modyi/ella` 在审核队列拒批（必填理由），本区保持待办不公开。
3. **源稿删除**：`alice` 删除《周末拼车征集》来源稿；甲、乙变为只读快照，合法回复保留。
4. **只一处撤成员资格**：`modyi` 在乙社区成员页对 `frank` 撤资格；`frank` 立刻无法读乙区，甲区不受影响。
5. **引用私密社区**：`ivan` 在甲区引用丁区回复；`frank` 只见无正文来源提示，`ivan/dana` 可见引用正文。
6. **作者改文时另区刚通过**：多区共享稿提交修订，慢社区拖住共同替换，“我的共享稿”显示每区状态。
7. **审核员不办本人帖举报 & 撤岗即失权**：`frank` 举报《甲区版务值班安排》，`modjia` 被回避，`karen` 可结案；撤 `karen` 审核员后后端直接 403。
8. **作者不能删他人合法回复**：只有本人可撤回自己的回复；他人回复仅版务带理由移除。
9. **分区搜索/通知不泄露**：`frank` 搜“书单”无丁区结果。
10. **个人屏蔽（本批次）**：直接运行 `../.venv/bin/python verify_blocks.py` 可一键复现全部屏蔽场景；
    或在页面上用任一账号在帖子讨论里点“屏蔽此人”、在“屏蔽管理”页查看/解除，切换账号核对：
    被屏蔽者正文不出现在树/搜索/通知，占位与引用占位可见；版务账号在“举报版务”页仍能看到原文并结案。

## 七、验证方式与实际验证结论（均为本交付中实际执行）

工作目录 `backend/`，Python 解释器 `/workspace/171-feature-2/.venv/bin/python`（基于 `/opt/python-3.12/bin/python3` 建 venv，
依赖按 `backend/requirements.txt` 从清华镜像安装）。

| 验证 | 命令 | 实际结果 |
| --- | --- | --- |
| 领域规则端到端（A–P 全部既有场景） | `../.venv/bin/python verify_scenarios.py` | **55/55 通过**（末次运行输出“场景验证汇总：55/55 通过”） |
| HTTP 路由/认证/权限码冒烟 | `../.venv/bin/python verify_http.py` | **HTTP 冒烟全部通过** |
| **个人屏蔽与阅读投影（八节点样例 + 7 个演示场景，76 项断言，含原始响应标记扫描）** | `../.venv/bin/python verify_blocks.py` | **76/76 通过，退出码 0** |
| 前端类型检查与生产构建 | `cd frontend && /opt/node-22/bin/npm run build`（`tsc -b && vite build`） | **零类型错误**，产出 `dist/index.html`、`assets/index-*.js`（约 195 kB）、`assets/index-*.css`（约 6.2 kB） |
| 真实端口 + 构建产物托管的屏蔽冒烟 | `STATIC_DIR=../frontend/dist ../.venv/bin/python -m uvicorn app.main:app --port 8000` 后用 httpx 以 `blk8_reader/blk8_b/blk8_mod` 真实登录访问 | `/api/health` 200；八节点 share=8：R 响应无任何 B 独有标记、2 处 B 占位（B2 已被版务下架故为 removed 态）、C/E 引用 `blocked_by_viewer=true/body=null`；`GET /` 与 JS/CSS 资产均 200；输出 `LIVE_SMOKE_OK` |
| 容器入口语法 | `sh -n backend/entrypoint.sh` | 语法 OK（Docker 镜像构建因本容器无 docker 未执行，已如实说明） |
| 100 字基线 | 种子脚本输出 | v1/v2 正文均为 **100 字符**；首启播种 13 用户、4 社区、逻辑日 1 |

`verify_blocks.py` 的 76 项断言覆盖：屏蔽 API 幂等/自屏蔽 400/名单隐私、八节点计数与父边深度、
原始流量零泄露、引用不可展开占位、搜索过滤与命中保留、成员表 `blocked_by_me` 视角隔离、
未读摘要口径、通知生成抑制与历史投影、解除重建与“不通知 B”、社区下架优先于解除、
屏蔽主帖作者、双向屏蔽、同刻两种次序、作者编辑引用、撤资格后解除、版务岗位原文视图与举报办结。

关键可追查能力（沿用基线并扩展）：

- **读取记录**：普通成员打开分区帖才记录“人 × 分享 × 实际读到的版本 × 逻辑日”，同版本去重；
  主帖作者被本人屏蔽、正文未交付时不登记读取。
- **审计**：申请、批准/拒批理由、撤岗、撤回、举报处置、待更正标记、回复编辑/移除全部落 `audit_events`；
  **个人屏蔽/解除是私人偏好，不写审计、不进入任何他人可见视图**。
- **快照核对**：审批项冻结提交文本；快照与不可变版本不一致时审批返回 409 `snapshot_mismatch`。
- **轻量迁移**：`database.run_light_migrations()` 在启动时为旧 SQLite 库补 `replies.parent_reply_id` 列；
  `user_blocks` 新表由 `create_all` 自动建立。

## 八、目录结构

```
.
├── Dockerfile                 # 多阶段：Node 构建前端 → Python 运行时托管
├── docker-compose.yml         # 一键启动 + 命名卷持久化 + 健康检查
├── README.md / CLAUDE.md
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI 入口、路由注册、轻量迁移、静态托管、SPA 回退
│   │   ├── models.py          # ORM（…/Reply.parent_reply_id/ UserBlock 个人屏蔽）
│   │   ├── database.py        # SQLite 会话 + run_light_migrations
│   │   ├── services.py        # 领域规则、屏蔽投影、树深度、通知可用性/未读摘要、版务目标视图、搜索过滤
│   │   ├── routers/
│   │   │   ├── communities.py # 社区/成员（成员行含 blocked_by_me）
│   │   │   ├── posts.py       # 共享稿/版本/审核/分享（含被屏蔽主帖标题投影）
│   │   │   ├── moderation.py  # 投影树、回复编辑、举报+target_view 岗位原文
│   │   │   ├── misc.py        # 搜索、投影通知、unread-summary、读取记录、审计
│   │   │   └── blocks.py      # 【新】个人屏蔽名单/屏蔽/解除
│   │   ├── serializers.py     # reply_tree_out 占位投影、block_out、notification 投影
│   │   ├── schemas.py deps.py security.py
│   ├── seed_data.py           # 虚构种子（重建基线，不包含屏蔽场景，屏蔽场景由 verify_blocks 自建）
│   ├── verify_scenarios.py     # 55 项既有领域场景断言
│   ├── verify_http.py          # HTTP 冒烟
│   ├── verify_http_timeline.py # 真实端口主时间线
│   ├── verify_blocks.py        # 【新】76 项个人屏蔽/投影端到端断言（含八节点样例）
│   └── entrypoint.sh
└── frontend/
    └── src/
        ├── App.tsx            # 导航（含屏蔽管理、通知可取未读角标）、路由
        ├── state.tsx          # 认证/路由/异步钩子 + BlocksProvider 屏蔽名单上下文
        ├── api.ts types.ts
        ├── pages/
        │   ├── BlocksPage.tsx # 【新】屏蔽管理（契约说明/名单/按 ID 屏蔽/解除）
        │   ├── SharePage.tsx  # 讨论树缩进、占位节点、不可展开引用、屏蔽/解除、回复编辑
        │   ├── NotificationsPage.tsx / SearchPage.tsx / CommunityPage.tsx …
        └── components/       # ReportList（岗位原文+移除）、ReviewQueue、ShareList（屏蔽主帖占位）…
```
