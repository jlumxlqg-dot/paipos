# 烤肉收银系统（Phase 0 MVP）

Windows 端本地收银软件，专为低配置 Win7 一体机（i3 / 4GB / 64GB）设计。
栈：**Python 3.8 + PyQt5 + SQLite + python-escpos**。

## 已实现功能（Phase 0）

- 登录（admin / cashier 双角色，初始 `admin / 1234`）
- 桌台总览：27 桌网格，状态色，5s 自动刷新
- 手动开台 / 点菜 / 加菜（按"轮次"出单，第 N 次推送后厨与前台）
- 自动加品规则：扫码桌按人数加小料/餐具，每桌 1 份生菜（券码桌不加）
- 退菜、整单取消、小票重打
- 结账：微信 / 支付宝 / 现金 / 美团券 / 抖音券 / 其他；现金自动开钱箱
- 美团 / 抖音 **券码核销**：扫码枪扫券号 → 自动开台 → 一桌一券
- 菜品 / 分类 CRUD，每个分类可配置出单到 `front` 或 `kitchen`
- 桌台增删改
- 数据统计：日营业额、支付方式分布、退款、券码、菜品销量 TOP
- 邮件备份：每日定时打包 SQLite + 配置发到指定邮箱
- 群推送：每日营业小结推送到飞书 / 钉钉 / 自定义 Webhook
- 全部数据本地 SQLite 永久保存（WAL 模式）

## Phase 1（云 + 小程序点餐）尚未做

需要先把微信支付商户号、域名、ICP 备案这些办妥后再启动。

---

## 给最终用户的安装步骤（你拷到老板店里）

### 1. 拿到安装包

在 GitHub 仓库的 `Actions` → 最新一次 `Build Windows Installer` 运行 → 下方 `Artifacts` 下载：
- `PaiPos-Installer.zip`（推荐，里面是 `烤肉收银_安装包_v0.1.0.exe`）

或者打 `git tag v0.1.0 && git push --tags` 触发后会自动发布到 Releases，可直接下载 .exe。

### 2. U 盘拷贝到收银机
1. 把 `烤肉收银_安装包_v0.1.0.exe` 拷到 U 盘
2. 插入 Win7 收银机，双击运行，按提示一路下一步
3. 安装位置默认 `C:\PaiPos\`，勾选"创建桌面快捷方式"和"开机自动启动"
4. 完成后桌面双击 `烤肉收银` 图标启动

### 3. 第一次启动配置
1. 用 `admin / 1234` 登录
2. 立刻进入"系统设置 → 账号"修改密码
3. "系统设置 → 打印机"里：
   - 前台打印机：USB 模式，填入 XP-80T 的 VID/PID（通常 `0x0483 / 0x5743`，老板那台拿设备管理器看）
   - 后厨打印机：同上（不同的 USB 口可能 VID/PID 一样，但 Windows 会给不同实例）
   - 点"打印测试"，两台都出纸即配置成功
4. "邮件备份"：填 SMTP 信息（QQ 邮箱用授权码不是密码，163 同理）
5. "群推送"：粘贴飞书/钉钉自定义机器人的 Webhook URL
6. "菜品管理"：录入实际菜品，删掉示例
7. "桌台管理"：核对 27 桌桌号

### 4. 升级
- 我发新版本 .exe → U 盘拷过去 → 双击覆盖安装
- `data\` 目录不会被卸载/覆盖，营业数据安全
- 新增/改字段时我会写迁移脚本

---

## 开发者本地运行

```bash
cd 烤肉收银系统
python3 -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

数据库会自动建在 `data/pos.db`，初始管理员 `admin / 1234`。

如果本机没有真实打印机，把 `config.local.json` 里的打印机类型改成 `dummy`：
```json
{"printers": {"front": {"type": "dummy"}, "kitchen": {"type": "dummy"}}}
```

---

## GitHub Actions 自动打包流程

仓库结构里的 `.github/workflows/build-windows.yml` 在每次 push tag 或手动触发时：
1. 在 windows-latest runner 装 Python 3.8 + 依赖
2. PyInstaller 打包 → `dist/PaiPos/`
3. choco 装 Inno Setup → 调 `installer/setup.iss` 生成 `烤肉收银_安装包_vX.exe`
4. 上传为 Artifacts，并在 tag 模式下发布到 Releases

**你只需要**：
1. 在 GitHub 建一个仓库
2. 把这整个目录 `git push` 上去
3. 在 Actions 标签页手动点 "Run workflow"，或打 tag 触发
4. 等 5–10 分钟，下载 Artifacts 里的 .exe

---

## 项目结构

```
烤肉收银系统/
├── main.py                  # 入口
├── requirements.txt
├── config.default.json      # 默认配置
├── app/
│   ├── config.py            # 配置加载
│   ├── db.py                # SQLite + 建表 + 种子数据
│   ├── services.py          # 业务逻辑（开台/加菜/结账/核销/统计）
│   ├── printer.py           # ESC/POS 打印 + 钱箱
│   ├── backup.py            # 邮件备份 + Webhook 推送 + 调度
│   └── ui/
│       ├── login.py
│       ├── main_window.py
│       ├── tables_view.py
│       ├── order_view.py
│       ├── coupon_view.py
│       ├── menu_admin.py
│       ├── stats_view.py
│       └── settings_view.py
├── data/                    # 运行时数据（.gitignored）
├── installer/setup.iss      # Inno Setup 脚本
└── .github/workflows/build-windows.yml
```

## 已知限制 / 后续要做

- 微信支付/支付宝商户接入：等收齐 mch_id + APIv3密钥 + 证书
- 美团/抖音券码 API：当前是手动登记模式，正式 API 需平台资质审核
- 顾客扫码点餐小程序：Phase 1 启动
- 老板手机端报表：用飞书/钉钉群推送代替
- 数据加密：当前是明文 SQLite，敏感字段（密码已 hash）
