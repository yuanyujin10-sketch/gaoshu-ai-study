# 找回密码与 QQ 邮箱

## 注册规则

注册时必须至少填写一种找回凭据：

- 密保问题 + 密保答案；
- QQ 邮箱（选填字段，但和密保问题至少填一项）。

只填密保问题不填答案、或只填答案不填问题都会被拒绝。规则同时在以下位置校验：

- 8100 账号服务 `/api/auth/register`、`/api/auth/register/client`；
- Windows/Android 本地 `/api/auth/register`；
- 各端注册页在提交前做同样的提示。

## 找回密码页

- 公网地址：`https://viberteach.com/static/recover.html`
- Windows 客户端平台模式登录页的「密保 / QQ 邮箱找回」会打开该页面。
- 两种方式：
  - 密保问题：`GET /account-api/api/auth/recovery?username=...` → `POST /account-api/api/auth/reset_password`；
  - QQ 邮箱验证码：`POST /account-api/api/auth/password-recovery/email/request` → `POST /account-api/api/auth/password-recovery/email/confirm`。
- 验证码 6 位、10 分钟有效、一次性、最多尝试 5 次；同一账号 60 秒内只发一次，单账号每小时最多 5 次，单 IP 每小时最多 20 次，全局每天最多 200 次。
- 请求验证码的响应不暴露账号是否存在；验证码只存哈希，不写日志。

## 发信配置

只配置在小主机 `C:\dsww\account-service\.env`（`.env*` 已在 `.gitignore` 中）：

```text
GAOSHU_SMTP_HOST=smtp.qq.com
GAOSHU_SMTP_PORT=465
GAOSHU_SMTP_USER=<发信 QQ 邮箱>
GAOSHU_SMTP_PASS=<QQ 邮箱 SMTP 授权码，不是 QQ 密码>
GAOSHU_SMTP_FROM=<发信 QQ 邮箱>
GAOSHU_SMTP_FROM_NAME=高数 AI 学习包
```

授权码泄露后可在 QQ 邮箱设置中撤销/重新生成；修改 QQ 主密码会使旧授权码全部失效。

## 相关版本与部署

- 账号服务新增 `email_recovery.py`、`email_recovery_codes` 表（启动时自动创建）；发信失败会作废本次验证码并返回 503。
- Windows 界面热更新：
  - `1.1.7.4`：注册表单密保/QQ 邮箱至少一项的提示与校验；
  - `1.1.7.5`：平台模式显示找回入口并打开找回密码页；
  - 本地分支 `1.1.7.6`：保留手机号找回入口，同时增加「密保 / QQ 邮箱找回」入口。
- Android 本地注册已同步注册规则；QQ 邮箱自动找回目前走 8100 账号服务，纯本地 Android 账号仍以密保问题找回为主。
- 热更新 HTML 由小主机 `/downloads/ui/...` 以 `application/octet-stream` 原始字节下发，避免 CDN 注入导致清单哈希不一致。
