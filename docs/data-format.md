# DATA-FORMAT —— 数据集的事件结构与字段字典

**最后更新：** 2026-10-08  
**本文记录：** `hhim8826/tenhou-houou-mjai` 的容器结构与 mjai 事件字段，供实现时逐项核对。  
**核实范围：** 仅 `tenhou-release-00005.parquet`（实测 `source = tenhou_to_mjai`）的**前 1000 局**。其余 source 组未核对，见 §6。  
**上位文档：** `docs/data.md`（数据来源、划分与剔除规则）

---

## 快速检查

**已核实（本次实测，2026-10-08）**

- 容器为 parquet，**每行一局**，共 6 列：`game_id` / `source` / `kyoku_first` / `aka_flag` / `n_events` / `events`
- `events` 为文本，一行一个 JSON 事件；首行 `start_game`，末行 `end_game`
- 事件类型共 **16 种**，见 §3
- `start_game` **只有 3 个字段**：`type` / `kyoku_first` / `aka_flag`——**无日期、无昵称、无段位或 rating、无天凤 log id**
- 赤五写作 `5mr` / `5pr` / `5sr`（**r 后缀**），**没有** `0m` / `0p` / `0s` 写法
- 牌张写法共 **37 种**：数牌 27 + 风牌 4 + 三元牌 3 + 赤五 3

**未核对**

- 另外两个 source 组（nanfeng 谱系、akochan-reviewer 谱系）的字段与写法
- 是否**所有**事件类型都不含时间信息（本次只确认了 `start_game`）
- `bakaze` 在西入局中的取值；`actor` 座位号与起家的对应关系

---

## 1. 容器结构

### 1.1 原始 parquet（`data/raw/`）

| 列 | 类型 | 内容 |
|---|---|---|
| `game_id` | string | 24 位十六进制，`events` 文本的 BLAKE2b 摘要，用于稳定标识与去重。**不是天凤 log id** |
| `source` | string | 该行来自哪个归档。本 shard 实测全部为 `tenhou_to_mjai` |
| `kyoku_first` | int8 | `0` = 半庄（東南戦）；`4` = 东风战（東風戦） |
| `aka_flag` | bool | 是否启用赤牌。本 shard 全部为 `true` |
| `n_events` | int32 | `events` 的行数 |
| `events` | string | 整局 mjai 日志，一行一个 JSON 事件 |

### 1.2 派生的 JSONL（`data/processed/`）

由 `scripts/parquet_to_jsonl.py` 生成：每行一局，`events` 由"一行一个 JSON 文本"解析为**事件对象数组**，并额外加入 `n_events_parsed`（解析后的事件数）。

⚠️ 该派生文件**不是字节级无损**：`json.loads` → `json.dumps` 保留键序，但会规范化转义与空白。**原始 parquet 始终是权威副本。**

> 尚未核对：`n_events` 列与 `events` 实际行数是否一致（可用 `n_events` 与 `n_events_parsed` 比对）。

---

## 2. 一局的结构

```
start_game                                     ← 全局信息，仅 3 个字段
  start_kyoku                                  ← 每局开始（含四家起手、宝牌指示牌、点数）
    tsumo / dahai                              ← 巡目内的摸与打
    chi | pon | daiminkan | ankan | kakan        ← 鸣牌
    reach → dahai → reach_accepted             ← 立直宣言
    dora                                       ← 杠后新宝牌指示牌
  end_kyoku
  ……（重复若干局）
end_game
```

本样本规模：1000 局共 **1,073,165 个事件**，即**平均 1073 事件/局**；`start_kyoku` 10,598 次，即**平均 10.6 个局/对局**；`dahai` 508,654 次，即**平均 509 次打牌/对局**。

---

## 3. 事件类型总表

按本样本出现次数降序：

| 事件类型 | 前 1000 局出现次数 | 作用 |
|---|---|---|
| `dahai` | 508,654 | 打出一张牌 |
| `tsumo` | 492,912 | 摸进一张牌 |
| `pon` | 11,897 | 碰 |
| `start_kyoku` | 10,598 | 一局开始 |
| `end_kyoku` | 10,598 | 一局结束（无字段，仅 `type`） |
| `hora` | 8,962 | 和了 |
| `chi` | 8,463 | 吃 |
| `reach` | 7,925 | 立直宣言 |
| `reach_accepted` | 7,657 | 立直成立 |
| `ryukyoku` | 1,687 | 流局 |
| `start_game` | 1,000 | 整局开始（每行一次） |
| `end_game` | 1,000 | 整局结束（每行一次，无其他字段） |
| `dora` | 902 | 新宝牌指示牌 |
| `ankan` | 520 | 暗杠 |
| `kakan` | 331 | 加杠 |
| `daiminkan` | 59 | 大明杠 |

注意 `reach`（7,925）比 `reach_accepted`（7,657）多，差额应为"宣言后未成立"的情形（例如宣言的那张牌被和了）。

另：本样本**没有**出现 `none` / `noop` / `error` 类事件。16 种是本样本的观测结果，不能保证全量没有更罕见的事件。

---

## 4. 字段字典

### 4.1 反复出现的字段

| 字段 | 含义 |
|---|---|
| `type` | 事件类型 |
| `actor` | 动作发起者的座位号（观测值 0–3；**座位号与起家的对应关系未核实**） |
| `target` | 被鸣牌或放铳者的座位号（观测值 0–3） |
| `pai` | 本事件涉及的那张牌 |
| `consumed` | 从**自己手牌**取出用于鸣牌的牌 |

### 4.2 各事件类型的字段并集（实测）

| 事件类型 | 字段数 | 字段 |
|---|---|---|
| `start_game` | 3 | `type` `kyoku_first` `aka_flag` |
| `start_kyoku` | 9 | `type` `bakaze` `dora_marker` `kyoku` `honba` `kyotaku` `oya` `scores` `tehais` |
| `tsumo` | 3 | `type` `actor` `pai` |
| `dahai` | 4 | `type` `actor` `pai` `tsumogiri` |
| `chi` | 5 | `type` `actor` `target` `pai` `consumed` |
| `pon` | 5 | `type` `actor` `target` `pai` `consumed` |
| `daiminkan` | 5 | `type` `actor` `target` `pai` `consumed` |
| `ankan` | 3 | `type` `actor` `consumed` |
| `kakan` | 4 | `type` `actor` `pai` `consumed` |
| `dora` | 2 | `type` `dora_marker` |
| `reach` | 2 | `type` `actor` |
| `reach_accepted` | 2 | `type` `actor` |
| `hora` | 5 | `type` `actor` `target` `deltas` `ura_markers` |
| `ryukyoku` | 2 | `type` `deltas` |
| `end_kyoku` | 1 | `type` |
| `end_game` | 1 | `type` |

### 4.3 若干字段的取值与语义

| 字段 | 出现位置 | 取值样例 | 说明 |
|---|---|---|---|
| `bakaze` | `start_kyoku` | `"E"` | 场风，用 §5 的同一套字母。**西入局的取值未核对** |
| `kyoku` | `start_kyoku` | `1` `2` | 第几局（观测值 1–4） |
| `honba` | `start_kyoku` | `0` | 本场数 |
| `kyotaku` | `start_kyoku` | `0` | 供托（立直棒数） |
| `oya` | `start_kyoku` | `0` `1` | 亲家的座位号 |
| `scores` | `start_kyoku` | `[25000, 25000, 25000, 25000]` | 四家点数，**按座位号索引** |
| `tehais` | `start_kyoku` | `[["2m","3m",...], ...]` | 四家起手牌，**按座位号索引**，每家 13 张 |
| `dora_marker` | `start_kyoku` `dora` | `"4s"` | **宝牌指示牌**（不是宝牌本身，字段名如此）；杠后每次用 `dora` 事件追加 |
| `tsumogiri` | `dahai` | `false` `true` | 是否摸切。注意本数据**不区分"手切/摸切"作为动作维度**（见 `docs/decision-scope.md` D3），此字段仅供参考 |
| `deltas` | `hora` `ryukyoku` | `[-500, -300, 2100, -300]` | 四家点数增减，**按座位号索引** |
| `ura_markers` | `hora` | `[]` `["N"]` | 里宝牌指示牌；无立直时为空数组 |

**鸣牌族三个字段的语义**（依字段名与样例值推断，**未逐条核对**）：

| 事件 | `consumed` | `pai` | `target` |
|---|---|---|---|
| `chi` | 手牌 2 张 | 从牌河取的那 1 张 | 打出该牌的人 |
| `pon` | 手牌 2 张 | 同上 | 同上 |
| `daiminkan` | 手牌 3 张 | 同上 | 同上 |
| `ankan` | 手牌 4 张 | 无此字段 | 无此字段 |
| `kakan` | 手牌 3 张 | 加杠所加的那 1 张 | 无此字段 |

> 数据集卡片记录了两种拼写差异，其中一条涉及**加杠赤五在 `consumed` 中的排列位置**。本 shard 的排列约定**未核对**。

---

## 5. 牌张表示法

| 类别 | 写法 | 种数 |
|---|---|---|
| 万 | `1m` – `9m` | 9 |
| 筒 | `1p` – `9p` | 9 |
| 索 | `1s` – `9s` | 9 |
| 风牌 | `E`（东）`S`（南）`W`（西）`N`（北） | 4 |
| 三元牌 | `P`（白）`F`（發）`C`（中） | 3 |
| **赤五** | **`5mr` / `5pr` / `5sr`** | 3 |

**特殊标记：赤牌用 `r` 后缀**，附在五的牌名之后。本谱系**没有** `0m` / `0p` / `0s` 这种写法（已实测：以 `0` 开头的牌张为零个）。`aka_flag` 在本 shard 全部为 `true`。

两点说明：

- `P` / `F` / `C` 与白 / 發 / 中的对应关系依 mjai 通行约定，**本次未从数据核实**（数据里只有字母本身）。
- 一条内部一致性检查：字牌计数中 `E`、`S` 各比 `W`、`N` 多出约 5,300 次，与 `bakaze` 取值为 `E` / `S`（每个 `start_kyoku` 记一次，10,598 个局对半分）相符 → 说明 `bakaze` 与手牌用的是同一套字母。

---

## 6. 已知边界与未核对项

按阻塞原因归类。

**卡在"只扫了部分数据"：**

| # | 事项 | 已知信息 |
|---|---|---|
| N1 | 另外两个 source 组（`nanfeng` 谱系、akochan-reviewer 谱系）的字段与牌张写法 | 卡片记录了**两种拼写**差异（大明杠新宝牌写在揭示它的打牌之前／之后；加杠赤五在 `consumed` 的位置）。本表只覆盖 `tenhou_to_mjai` |
| N2 | 是否**所有**事件类型都不含日期 | 本次只确认 `start_game` 无日期。要断言全局无时间信息，需扫全部事件字段的并集 |
| N3 | 16 种事件类型是否为全集 | 罕见事件（如特殊的途中流局形态）可能在 1000 局样本里未出现 |

**卡在"字段语义未核实"：**

| # | 事项 | 已知信息 |
|---|---|---|
| N4 | `hora` 是否**真的不含**役种、番数、和了点数的明细 | 本谱系的 `hora` 只有 `actor` / `target` / `deltas` / `ura_markers`。若确为如此，则无法从本谱系直接得到役种与和了点明细；**未与其他谱系对照** |
| N5 | `ryukyoku` 的 `deltas` 全 0 与非全 0 的含义区分（荒牌流局 / 途中流局 / 听牌罚符） | 观测到 `[0,0,0,0]` 与 `[-1000,-1000,3000,-1000]` 两类，未核对判定依据 |
| N6 | `actor` 座位号与起家 / `oya` 的对应关系 | 观测值 0–3，未核对 0 是否即起家 |
| N7 | `bakaze` 在西入（延長戦）局的取值 | 样本中只见到 `E` |
| N8 | `n_events` 列与 `events` 实际行数是否一致 | 可用派生文件的 `n_events_parsed` 比对 |

---

## 7. 来源与核实方法

- 数据集卡片：<https://huggingface.co/datasets/hhim8826/tenhou-houou-mjai>（本机 2026-10-08 抓取）
- 本次实测对象：`data/raw/tenhou-release-00005.parquet`（21,724 局，69,035,235 字节），取**前 1000 局**
- 扫描脚本：`scripts/inspect_events.py`
- 扫描原始输出：`.agent/inspect-1000.txt`（仅本机可见，不入库）
- 转换脚本：`scripts/parquet_to_jsonl.py`

> 本表的字段来源是**实测**，不是数据集卡片的自述；卡片自述与实测相符的部分（6 列、首尾事件、赤牌启用）未逐条在本文件重复标注。
