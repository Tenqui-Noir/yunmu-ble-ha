# Yunmu BLE Meter for Home Assistant (experimental)

[简体中文](#简体中文) · [English](#english)

## 简体中文

一个**非官方、实验性、只读**的 Home Assistant 自定义集成，通过 BLE GATT 本地读取已实测的云木预付费电表（YM-M4-BE）。不需要云木账号、云端服务器或远端 API。

> ⚠️ **不是官方产品，也未经过长期稳定性及电表厂商安全认证。** 目前仅在单台设备上验证了本地报文，Home Assistant / ESPHome Bluetooth Proxy 的实际链路尚待真机验收。对其他云木型号、固件版本不作兼容承诺。

### 已有功能

- 原生 HA 配置流程，支持通过 `YUNM*` 广播自动发现或手动输入蓝牙 MAC 地址。
- 剩余电量 `kWh`、累计用电量 `kWh`、上次成功抄表时间三个传感器，以及设备页面中的 **立即抄表** 按钮（手动读取至少间隔 5 秒）；累计电量采用 `total_increasing`，便于能源统计。
- 通过 HA Bluetooth Manager 解析连接路径，可尝试走具有**主动连接功能**的 ESPHome Bluetooth Proxy。
- 一次连接只发送一个已验证的读取命令；每次结束主动断开。
- `txMsgId` 从 `0x00` 递增到 `0xFF` 后回绕；密钥探测的每次请求也消耗一个编号，避免重复使用同一请求编号。
- 默认每 **10 分钟**自动抄表一次，可设 5～120 分钟。可在设备页面的 **配置 → 自动抄表间隔** 直接修改，或在 **设置 → 设备与服务 → Yunmu BLE Meter → 配置** 中修改，保存后自动重载生效。点击设备中的 **立即抄表** 可手动读取一次；抄表进行中或 5 秒内重复点击会拒绝执行。读取失败不会触发高速重试。
- 抄表失败后保留最近一次成功读取的传感器数值（从未成功读取过时仍显示不可用）；连续 **3 次**实际抄表失败时，在 HA 通知中心创建**一条**通知，之后不重复提醒，直到成功一次才重新计数。**上次成功抄表时间**仅在成功时更新；通知不会推送到手机。
- **低电量提醒阈值**：设备页面的配置数字实体可设置剩余电量阈值（0～1000 kWh，默认 **10 kWh**；设置为 **0** 关闭提醒），也可通过集成的 **配置** 页面修改。成功抄表时剩余电量 ≤ 阈值，HA 通知中心提示一次；持续低电量期间不重复提醒，只有重新抄到高于阈值的数值后才会允许下一次提醒。不会因抄表失败或保留的旧数据发送低电量提醒，也不发送手机推送。
- **两个互不混淆的金额传感器**：**预估电费余额**（剩余 kWh × 当前电价，充值后随剩余量增加），以及 **累计用电花费（预估）**（由累计用电量的新增消耗 × 当次电价累加，与充值无关）。金额单位均为 CNY；电价默认 0.70 元/kWh，可在设备页面的「配置 → 电费单价」实体中修改，不再在集成的选项弹窗中显示。累计花费标记为 `total_increasing`，可以在支持统计变化值的卡片里按日、周、月、年查看花费；周期用电量则直接使用原来的「累计用电量」实体，不再额外创建日/周/月/年传感器。
- 累计花费首次初始化是电表累计用电量 × 当时电价，表示**电表历史用量的估算费用**，并不等于当前租户自己支付过的费用；后续只对新增用电增量计价。计费检查点保存在 HA 本地，可跨重启/配置重载保留；修改电价不会重新计算此前累计的花费，但价格生效点只能精确到两次成功抄表之间。新金额传感器**不会自动回填创建之前的 Recorder 历史金额记录**。如电表累计计数出现回退，保留此前累计费用，重设本地计费基准，不凭空增加费用。
- **只读**：不提供充值、清零、拉合闸或任意报文下发。

### 官方小程序兼容性（重要）

协议包含 `txMsgId` 请求编号。实验观察到，重复使用相同编号可能导致电表不回复；本地提前使用官方下一次预计分配的编号后，官方小程序曾提示「设备下发未响应，请稍后重试」。取消并重新发起官方抄表后，该次测试恢复正常。

**目前尚未通过 HCI 记录完全证明这次官方报错由编号碰撞造成，故不能给出可靠的冲突概率。** 官方客户端与本集成同时使用时可能发生读取超时；也不能保证所有设备和异常都能自动恢复。

- 使用官方小程序抄表、充值及重要操作前，建议在 HA **设置 → 设备与服务** 暂时**禁用此集成**；完成后再启用。
- **充值、缴费、拉闸、合闸等敏感流程期间，不要运行本集成。**
- 官方小程序报错后，先停止本集成再使用官方功能，不要高频反复尝试。
- 避免不必要的高频轮询（默认 10 分钟）；与官方小程序的绝对零冲突**无法保证**。

### 通过 HACS 安装（推荐）

如果 Home Assistant 已安装 [HACS](https://www.hacs.xyz/)，可以直接点击：

[在 HACS 中打开 Yunmu BLE Meter](https://my.home-assistant.io/redirect/hacs_repository/?owner=Tenqui-Noir&repository=yunmu-ble-ha&category=integration)

或者在 **HACS → 右上角三个点 → 自定义存储库** 中添加：

```text
https://github.com/Tenqui-Noir/yunmu-ble-ha
```

选择类型 **Integration（集成）**，添加后在 HACS 搜索并下载 **Yunmu BLE Meter (Experimental)**，然后**重启 Home Assistant**，再到 **设置 → 设备与服务 → 添加集成** 搜索 `Yunmu BLE Meter (Experimental)` 并配置蓝牙 MAC 地址。

**前提**：HA 已有可执行主动 GATT 连接的蓝牙适配器或 ESPHome Active Bluetooth Proxy；HACS 负责下载安装，不会提供蓝牙硬件。

### 安装（手动，备选方式）

1. 确保 Home Assistant 已配置蓝牙适配器，或安装 ESPHome **Active Bluetooth Proxy**（仅被动扫描的代理无法连接 GATT）。尤其 HAOS 运行在 Hyper-V 时，通常需要远程主动代理或可直通的蓝牙适配器。
2. 将仓库中的 `custom_components/yunmu_ble` 目录复制到 HA 配置目录下的 `custom_components/yunmu_ble`，重启 HA。
3. 进入 **设置 → 设备与服务 → 添加集成**，搜索 `Yunmu BLE Meter (Experimental)`，输入电表的 BLE MAC 地址，或者从发现提示中确认设备。
4. 设备页面可点击 **立即抄表** 立即读取；可在设备页面直接设置 **自动抄表间隔**，或进入集成的 **配置** 修改；如果读数不可用，请检查 HA 蓝牙日志、可连接适配器和代理的 BLE 覆盖范围。
5. 需暂停抄表时，在设备与服务中禁用集成。初次配置无需通过 BLE 写入任何控制命令。

**尚未真机验收：** 本仓库的自动测试只验证已捕获的 BLE 协议报文，无法覆盖代理实际连接、不同 ROM/固件的通知订阅行为或长期稳定性。安装前建议备份 HA 配置，首次试验完成后用官方小程序确认抄表正常。

### 协议依据

- UART GATT 服务：`49535343-fe7d-4ae5-8fa9-9fafd205e455`
- Write Without Response：`49535343-8841-43f4-a8d4-ecbe34729bb3`
- Notify：`49535343-1e4d-4bd9-ba61-23c647249616`
- 读请求 ID 0：`D4D5D5C4DD`；ID 1：`D4D4D5C7DC`
- Notify：20 字节，响应 XOR 密钥由首字节与 `0x01` 异或推导；返回值的第二字节回显请求 ID；偏移 7～10、11～14 两个 32 位大端字段分别代表剩余、累计电量（除以 100 得 kWh）。
- **充值后协议修正（2026-10-22）：** 此前误把解码后偏移 3～4 固定为 `61 00`，充值一次后实际收到 `62 00`，当时管理系统有 98 条充值记录（`0x62=98`）。因此这两个字节不再参与固定头校验；按**疑似小端 16 位累计充值计数**解析并仅记入 DEBUG 日志，不暴露为传感器。该含义和溢出规则仍未证实，`0xFF → 0x0100` 仅做离线结构测试，不代表经过真实电表验证。
- 响应末尾完整性/校验字段**尚未破解**：现有实现只检查结构、匹配编号和数值范围，**不能当作已完成 CRC 验证**。
- **混淆密钥按台不同（2026-11-23）：** 读表帧的异或密钥并非固定 `0xD5`。现场已确认三种：`0xD5`、`0xAA`、`0x3E`，对应回包密钥分别为 `0x91`、`0xD7`、`0x05`。帧本身是自描述的——**第 3 个字节等于密钥本身**，第 1 个字节等于 `0x01 ^ 密钥`——因此可以从 `0x00` 到 `0xFF` 逐个尝试，收到与当前请求编号匹配且结构有效的 Notify 即命中。本集成先试已知密钥，未命中再扫描其余密钥，并缓存成功结果；缓存密钥读取失败时会清除缓存并在后续读取中重新发现。
- **响应密钥无需配置：** 回包第一个字节异或 `0x01` 即为响应密钥（`0x90→0x91`、`0xD6→0xD7`、`0x04→0x05`），解码后首字节必定是 `0x01`，可据此自校验。
- **同一 txMsgId 会被丢弃：** 连续两次使用同一个编号，第二次不会收到回包。编号应从 `0x00` 递增到 `0xFF` 再回绕，而不是只在 0/1 之间轮换。密钥发现的每次探测也使用下一个编号，成功或完整扫描结束后从实际消耗的编号继续。
- 数值范围与帧格式仅针对已观测到的 YM-M4-BE 样本；切勿将推导的五字节格式用于其他未知电表操作。

### 开发与测试

```bash
python -m pip install pytest ruff
python -m pytest -q
ruff check .
python -m compileall -q custom_components tests
```

### 版本与发行

发行版本以 `custom_components/yunmu_ble/manifest.json` 中的 `version` 为准。准备发行时先更新此版本，并在本地运行上方完整检查。v0.1.5 包含不同电表的 XOR 请求密钥自动发现、响应密钥自动推导、密钥发现与请求编号同步修复，以及协议和协调器回归测试。感谢 PR #2 的贡献者 [@yxxbc](https://github.com/yxxbc)，也感谢 Issue #1 中分享实测数据的用户。

版本提交已合并到 `main` 且检查通过后，创建与 manifest 版本完全一致的 `vX.Y.Z` Tag 并推送，例如：

```bash
git tag -a v0.1.5 -m "Yunmu BLE Meter v0.1.5"
git push origin v0.1.5
```

`.github/workflows/release.yml` 的 GitHub Tag glob 先筛选 `v*.*.*` 候选，工作流随后严格校验 `vX.Y.Z` 格式，格式不符会失败且不会创建 Release。发行前会确认 Tag 指向 `main` 历史、Tag 版本与 manifest 完全一致，并重新运行完整 CI。任一校验或测试失败都会阻止创建 Release。修正代码并合并后，可删除尚未产生 Release 的失败 Tag，再在修正后的 `main` 提交上重建并推送该版本 Tag；已存在的 Release 不会被覆盖。通过后工作流使用 GitHub 自动生成的 Release Notes，并附上本次变更与致谢。工作流不生成额外压缩包，Release Tag 保留仓库原有的 `custom_components/yunmu_ble` 目录结构，可继续通过 HACS 安装。

后续计划：真机验证 Bluetooth Proxy、完善断线及掉包行为测试、确认 Notify 校验算法；暂不支持写操作。

## English

Experimental, unofficial **read-only** Bluetooth Low Energy integration for Yunmu prepaid electricity meters, based on a single observed YM-M4-BE unit. It exposes remaining electricity (kWh), cumulative consumption (kWh), timestamp of the last successful read, a configurable device-level polling interval (5–120 minutes, default 10), and a rate-limited manual **Read now** button (5-second cooldown). It does not contact Yunmu's servers. After a failed read, previously valid sensor values remain visible, and one Home Assistant persistent notification is created on the third consecutive failure. A successful read resets the failure streak. Two monetary sensors expose estimated remaining balance (remaining kWh × current price) and estimated cumulative spending (accumulated usage deltas × price), both in CNY. Recharge affects balance but not spending. The spending sensor uses total_increasing for period-change cards, persists a price-aware local checkpoint, and does not retroactively reprice older usage. Its initial lifetime value includes prior meter usage and its statistics are not backfilled. The configurable low-electricity threshold (0–1000 kWh, 10 kWh by default; 0 disables) creates a separate persistent notification only when a successful reading is at or below the threshold, once until a later reading rises above it. This does not send a mobile push notification.

**Important:** The observed `txMsgId` counter may be subject to duplicate filtering. In one experiment, the official mini-program timed out after a local read intentionally used the expected next ID; cancelling and re-reading restored operation. The root cause and collision frequency are unproven. Disable this integration before payment, recharge, or other important official meter operations. The response's trailing integrity bytes have not yet been decoded, and no complete checksum verification is implemented.

Home Assistant Bluetooth and an active, connectable BLE adapter / ESPHome Bluetooth Proxy are required. Install `custom_components/yunmu_ble` into your HA configuration and restart. This code has offline protocol tests but **has not yet been hardware-tested through HA or an ESPHome proxy**.

The request XOR key varies by meter. The integration tries the three observed keys (`0xD5`, `0xAA`, and `0x3E`) first, then probes the remaining byte values and caches a key after a structurally valid response with the matching `txMsgId`. Each probe advances the request ID, which cycles from `0x00` through `0xFF`. A failed read using a cached key clears it so a later read can rediscover the meter's key. The response XOR key is derived from the first response byte. These rules reflect observed packets and remain subject to real-device validation.

### Versioning and releases

The version in `custom_components/yunmu_ble/manifest.json` is authoritative. Update it for a release, run the complete checks above, and merge the change to `main`. Version 0.1.5 adds per-meter request XOR key discovery, response-key derivation, synchronized request IDs during discovery, and protocol/coordinator regression tests. Thanks to PR #2 contributor [@yxxbc](https://github.com/yxxbc) and the user who shared field data in Issue #1.

Create and push a matching `vX.Y.Z` tag to start the release workflow. For example, after the `0.1.5` manifest change is on `main`:

```bash
git tag -a v0.1.5 -m "Yunmu BLE Meter v0.1.5"
git push origin v0.1.5
```

GitHub's tag glob first selects `v*.*.*` candidates, then the workflow strictly validates the `vX.Y.Z` format. Invalid candidates fail without creating a Release. The workflow checks that the tag points to `main` history and exactly matches the manifest, then reruns the full CI suite. A version mismatch or failed check stops release creation. After fixing and merging the issue, delete a failed tag that has no Release and recreate it on the corrected `main` commit. Existing Releases are never overwritten. GitHub-generated Release Notes include the change summary and attribution. The workflow does not build an archive, so the existing HACS repository layout remains intact.
