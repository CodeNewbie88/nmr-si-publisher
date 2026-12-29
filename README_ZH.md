<div align="center">

<img src="./assets/banner.png" alt="nmr-si-publisher — 发表级无界面核磁SI谱图排版与结构信号归属 Agent Skill" width="100%"/>

<br/>

**发表级无界面核磁SI谱图排版与结构信号归属 Agent Skill**

[English](./README.md) | 简体中文

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%20%2B%20MestReNova%2012%2B-0f766e.svg)](#2-必须环境与前置依赖)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)](#2-必须环境与前置依赖)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Compatible-1e3a5f.svg)](#3-安装方式)

*只需提供原始 Bruker 核磁数据、初步处理过的 `.mnova` 文件与标有化学位移的 ChemDraw `.cdx` 结构图，即可在后台完全静默生成发表级全矢量 SI PDF、可编辑 SI Word、单文件 5 面板 ACS 1996 标准 `.cdxml` 以及学术三线表信号归属 Word，全程零前台弹窗干扰。*

</div>

---

## 目录

- [1. 项目简介与核心工作流](#1-项目简介与核心工作流)
- [2. 必须环境与前置依赖](#2-必须环境与前置依赖)
- [3. 安装方式](#3-安装方式)
- [4. 必须准备的前置材料](#4-必须准备的前置材料)
- [5. 新对话快速上手提示词](#5-新对话快速上手提示词)
- [6. 输出成果与可视化样例](#6-输出成果与可视化样例)
- [7. 仓库目录结构](#7-仓库目录结构)
- [8. 科研诚信、隐私安全与免责声明](#8-科研诚信隐私安全与免责声明)
- [9. 已知局限与后续计划](#9-已知局限与后续计划)
- [10. 学术引用与开源协议](#10-学术引用与开源协议)

---

## 1. 项目简介与核心工作流

在天然产物化学、有机合成及学位论文写作中，整理 *Journal of Natural Products*、*Organic Letters* 等期刊要求的核磁 Supporting Information（SI）既繁琐又极易踩坑：MestReNova 自动生成的灰色溶剂峰标签删不掉、GSD 峰色规则把峰位强制改成深蓝 `#000080`、1H 谱积分横线穿过峰底、2D 谱外部投影把强溶剂峰放大并平顶截断、Word 三线表暗藏分页黑方块标记……

`nmr-si-publisher` 将整套波谱学判据与无界面工程防坑工艺封装为一套**跨平台可复用的六阶段门禁式 Agent Skill**，原生支持 Antigravity、Claude Code、Codex、Cursor 等兼容 `SKILL.md` 规范的 AI Agent。

### 1.1 核心特性与解决痛点

| 核心特性 | 解决的实际痛点 |
| :--- | :--- |
| **100% 后台静默无界面运行** | 通过 `MestReNova.exe -nogui` 后台隐藏执行，全程零前台弹窗、不抢占桌面焦点。 |
| **2D 外部投影零截顶与动态范围分流** | 自动中转中文/非 ASCII 路径、洁净重导原始数据并清除 `Predicted` 预测页；严格在 1D 标峰前绑定 2D 外部投影，动态范围超 `20:1` 时原生支持**方案 A**（纯线性零截顶，`0.20–0.22`）与**方案 B**（`trace_c13_scale_peaks` 弱碳抬高 ＋ `trace_h1_anchor_peak` 氢谱防截顶）。 |
| **ACS 期刊级 1D 排版与防遮挡** | 字号精准校准至 ACS SI 100% 缩放观感（峰位/积分约 `8.5 pt`，坐标轴约 `6.0 pt`），1H 积分横线稳居基线下方，并通过无损顶部留白防撞引导线（原始数据 100% 比特不变）。 |
| **波谱一致性核查与伪峰过滤** | 自动核验化学位移、积分比例与碳数一致性，剔除 HMBC 强单峰 `1JCH` 残余卫星双峰与 HSQC F1 折叠伪峰。 |
| **单文件 5 面板 ACS 1996 `.cdxml`** | 单文件汇总 5 个规范版本：全自动小环双键 `Auto`（杜绝 ChemDraw 外翻）、杂原子双键主副线双裁切、Panels 2/3/5 环内禁入预检、第 4 面板 2D 碰撞门禁与可选 `panel4_scale`、第 5 面板放大 `1.50×`（`21.60 pt`）黑碳蓝氢位移，并内置 `sync_cdxml_to_docx.py` 支持用户手动精修后无损增量同步至 Word。 |
| **合规学术三线表 Word 输出** | 输出 XML 质检通过的 `.docx`（`Times New Roman` ＋ 宋体、零软回车、零大纲、零分页黑方块），默认支持 **Table 1（新化合物，自动 4/5/6 列）**，可选 **Table 2（已知化合物文献对比表，支持跨溶剂与跨场强标注）**。 |
| **程序化 ＋ 近景视觉双重 QA 门禁** | 自动校验 PDF 实际字号、1D 溶剂标注矢量净空（`≥ 2.5 pt`）与轴端刻度防裁切、600 dpi 2D 截顶异常、CDXML 环内双键/环外编号/第 4 面板箭头碰撞、Word XML 合规性与原文件 SHA-256 完整性，并强制高清目检 300 dpi 1D 溶剂特写、250 dpi 投影条带与独立 600 dpi `fig_2d_corr.png`。 |

### 1.2 六阶段门禁工作流

```mermaid
flowchart LR
    S0["阶段 0\n静默环境预检\n(check_env.py)"] --> S1["阶段 1\n输入完整性检查\n与谱图清单确认"]
    S1 --> S2["阶段 2\n数据一致性与\n2D动态范围核查"]
    S2 -->|发现数据矛盾| STOP1["立即终止并报告\n（严禁编造数据）"]
    S2 -->|核验无误| S3["阶段 3\n静默全自动生成\nMnova -nogui + CDXML + DOCX"]
    S3 --> S4["阶段 4\n组装自包含目录\n<原名>-SI样式/"]
    S4 --> S5["阶段 5\n程序化＋视觉局部\n双重QA门禁"]
    S5 -->|排版/视觉问题| S3
    S5 -->|数据冲突| STOP2["立即终止并报告"]
    S5 -->|全部通过| DONE["交付全部成果\n（原文件SHA-256未改）"]
```

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 2. 必须环境与前置依赖

> **商业软件版权声明**：本开源仓库仅包含自动化脚本、排版模板参数与工作流规则，**不包含** MestReNova 或 ChemDraw 软件本体，请确保本机已安装合法授权的 MestReNova。

| 组件 | 最低要求 | 说明 |
| :--- | :--- | :--- |
| **操作系统** | Windows 10 / 11 | 需要 Windows 桌面版 MestReNova 支持 `-nogui` 命令行模式 |
| **MestReNova** | 12.0 及以上（正版） | 支持 `-nogui` 无界面调用；脚本自动通过 `MNOVA_EXE` 环境变量、`PATH`、注册表及常见路径探测 |
| **Python** | 3.9 及以上 | 一行命令安装依赖：`pip install -r requirements.txt`（含 `PyMuPDF`、`python-docx`、`lxml`、`Pillow`、`numpy`） |
| **系统字体** | `Arial`、`Times New Roman`、宋体（`SimSun`） | Windows 系统默认自带 |
| **ChemDraw** | 可选（18 及以上 / 20） | 仅在你需要手动打开编辑生成的 `.cdxml` 文件时需要 |

随时可静默运行阶段 0 自检脚本确认本机环境是否就绪：

```powershell
python "<Skill路径>/scripts/check_env.py"
```

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 3. 安装方式

### 3.1 通过 AI Agent 一键安装（推荐）

直接将下面这段话复制发给 **Antigravity**、**Claude Code**、**Codex**、**Cursor** 或其他支持 `SKILL.md` 的 AI Agent：

> 请帮我安装这个 GitHub 仓库里的 `nmr-si-publisher` Skill：`https://github.com/CodeNewbie88/nmr-si-publisher`
> 1. 克隆仓库，并将其中 `skills/nmr-si-publisher/` 目录复制到我的全局 Agent skills 目录（如 `~/.agents/skills/nmr-si-publisher/` 或你当前平台对应的全局 skills 目录）。
> 2. 按仓库根目录的 `requirements.txt` 安装所需 Python 依赖（`PyMuPDF`、`python-docx`、`lxml`、`Pillow`、`numpy`）。
> 3. 静默运行 `scripts/check_env.py` 检查 MestReNova 无界面模式、Python 库与系统字体是否就绪，并把体检结果告诉我。

### 3.2 生态命令行安装（`npx skills`）

```bash
npx skills add CodeNewbie88/nmr-si-publisher
pip install PyMuPDF python-docx lxml Pillow numpy
```

### 3.3 手动克隆安装

```powershell
git clone https://github.com/CodeNewbie88/nmr-si-publisher.git
cd nmr-si-publisher
pip install -r requirements.txt
```

将 `skills/nmr-si-publisher/` 复制到你使用的 Agent 对应目录即可自动生效：

| AI Agent / 平台 | 全局 Skills 自动发现目录 |
| :--- | :--- |
| **Antigravity / 通用跨平台标准** | `~/.agents/skills/nmr-si-publisher/` |
| **Claude Code** | `~/.claude/skills/nmr-si-publisher/` |
| **Codex** | `~/.codex/skills/nmr-si-publisher/` |
| **单项目局部使用（任意 Agent）** | `<你的项目目录>/.agents/skills/nmr-si-publisher/` |

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 4. 必须准备的前置材料

启动工作流前，请将以下 **3 类必要前置文件** 整理在同一个单体化合物文件夹中。

### 4.1 输入输出一览简图

<div align="center">
  <img src="./assets/inputs_diagram_zh.png" alt="nmr-si-publisher 必须前置材料与输入输出一览简图" width="100%"/>
</div>

### 4.2 前置材料最低门槛说明

1. **原始 Bruker 核磁数据目录（`1/`、`2/`、`3/`……）**
   - **强制基线**：`1H`（含 `fid`、`acqus`）与 `13C`（含 `fid`、`acqus`）。
   - **可选二维谱 / DEPT**：`COSY`、`HSQC`、`HMBC`、`NOESY`、`ROESY`、`DEPT-135`。若化合物未测某张二维谱（例如未测 `NOESY`），Agent 会在阶段 1 列出实测清单向你确认，并自动优雅降级适配 SI 图号、2D 图例箭头及 Table 1 列数（4 列、5 列或 6 列）。
2. **初步处理过的 MestReNova 文件（`<化合物名>.mnova`）**
   - 将该化合物所有已测 1D、2D 谱汇总于同一份 `.mnova` 文件中。
   - 已做初步氘代溶剂定标（内置 `DMSO-d6`、`CDCl3`、`CD3OD`、`Acetone-d6`、`Pyridine-d5`、`CD3CN`、`D2O`、`C6D6` 8 种常见溶剂标准峰库）、初步 1H/13C 标峰与 1H 积分。
3. **标有化学位移的 ChemDraw 结构图（强烈推荐 `.cdx` 格式）**
   - 画出确认后的结构式，并在各原子旁标上与 `.mnova` 峰位一致的 `13C` 和 `1H` 位移值，供阶段 2 自动交叉核验。
   - **为何优先 `.cdx`？** MestReNova 12 无界面脚本原生支持直接导入二进制 `.cdx`（也已支持标准 MDL V2000 `.mol` 自动降级导入，不支持直接导入 `.cdxml`），脚本会自动剥离原 `.cdx` 中的文字标注再将干净矢量结构嵌入 `.mnova`。
   - 如果你是初学者、还不熟悉如何做初步定标或标注，可直接参考内置指南：[`skills/nmr-si-publisher/references/user_prep_guide.md`](./skills/nmr-si-publisher/references/user_prep_guide.md)。

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 5. 新对话快速上手提示词

安装完成后，在任意新对话中附上你的化合物文件夹路径即可一键调用：

**处理新化合物（默认模式：Table 1 一维加二维三线表）：**
```text
请使用 nmr-si-publisher 处理这个化合物的核磁数据：<你的化合物文件夹路径>。
该化合物为新化合物，请按规则先完成环境自检与数据一致性核查；若有高动态范围或碳编号需要确认请告知我，无误后静默生成全套 SI 谱图、5 面板结构式与信号归属三线表。
```

**处理已知化合物（可选模式：Table 2 文献对比三线表）：**
```text
请使用 nmr-si-publisher 处理这个已知化合物的核磁数据：<你的化合物文件夹路径>。
信号归属表格请使用已知化合物文献对比模式（Table 2），文献核磁数据如下：<粘贴或附上文献表格>。
```

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 6. 输出成果与可视化样例

### 6.1 自包含输出目录结构

所有成品统一收入原 `.mnova` 同级目录下新建的自包含文件夹 **`<原mnova文件名>-SI样式/`**，原目录不新增任何散落临时文件，且所有原始文件均经过 SHA-256 哈希校验确认零改动：

```text
<原mnova文件名>-SI样式/
├── <名称>-格式已处理.mnova        # 格式化完成的无结构式谱图（便于后续微调）
├── <名称>-含结构式.mnova          # 嵌入干净纯黑结构式的完整谱图
├── <名称>-SI谱图样稿.pdf          # 100% 全矢量 A4 发表级 SI PDF（Figure S1–Sn）
├── <名称>-SI谱图样稿.docx         # 可编辑合规 SI Word 文档
├── <名称>-信号归属.docx           # 杂原子彩粗编号图＋2D相关图＋学术三线表（Table 1 / Table 2）
├── <名称>-结构式.cdxml            # 目录内唯一标准 ACS 1996 ChemDraw 文件（含全部5个版本）
└── 单张高清谱图/                  # 逐张自动裁边 600 dpi 高清 PNG（Figure_S1..Sn）
```

### 6.2 公开开源实测样例：布洛芬（600 MHz，CDCl3）

本仓库全部示范文件均基于 **MIT 开源协议实测 600 MHz 布洛芬（`C13H18O2`，CAS 15687-27-1，600 MHz / 150 MHz，CDCl3）Bruker 原始核磁数据**（数据来源：[`cheminfo/bruker-data-test`](https://github.com/cheminfo/bruker-data-test/tree/main/data/zipped/ibuprofen)，为保持仓库轻量，原始二进制 Bruker 数据仅附开源下载链接），由本套脚本无界面全流程现场生成，不含任何未发表实验室数据（完整文件见 [`examples/ibuprofen_demo/`](./skills/nmr-si-publisher/examples/ibuprofen_demo/README.md)）。

#### 6.2.1 发表级 5 页 100% 全矢量 SI 谱图成品（Figure S1–S5）

*（无界面 `MestReNova -nogui` 静默输出：ACS 100% 缩放字号校准、1H 积分横线稳居基线正下方、清晰 `CDCl3` 溶剂标注、相敏 Edited HSQC 红正 `CH`/`CH3` 与蓝负 `CH2` 双色分辨、方案 A 二维外部投影零截顶——点击直接查看 5 页全矢量成品 PDF：[`ibuprofen-SI谱图样稿.pdf`](./skills/nmr-si-publisher/examples/ibuprofen_demo/ibuprofen-SI谱图样稿.pdf)）*

<div align="center">
  <img src="./assets/output_si_spectra_showcase.png" alt="发表级5页全矢量SI核磁谱图成品展示（布洛芬 600 MHz CDCl3）" width="100%"/>
</div>

#### 6.2.2 单文件 5 面板 ACS Document 1996 标准 `.cdxml` 成品

*（上左：纯黑无编号；上右：纯黑带碳号 `1–13`；中左：杂原子红粗带碳号；中右：2D COSY/HMBC 关键相关图与无警告图例——第 1–4 面板严格维持 `14.40 pt`；下左：独立放大 `1.50×`（`21.60 pt`）的带碳号黑碳蓝氢位移标注结构及配色图例）*

<div align="center">
  <img src="./assets/output_cdxml_5panel.png" alt="5面板ACS 1996标准ChemDraw结构式总览（布洛芬公开样例）" width="88%"/>
</div>

#### 6.2.3 学术三线表信号归属 Word 成品（Table 1 与 Table 2）

<div align="center">
  <img src="./assets/output_tables_showcase.png" alt="学术三线表信号归属Word成品展示（布洛芬 Table 1 与 Table 2）" width="100%"/>
</div>

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 7. 仓库目录结构

```text
nmr-si-publisher/
├── README.md                              # 英文主文档
├── README_ZH.md                           # 简体中文文档（本文件）
├── LICENSE                                # MIT 开源协议
├── CITATION.cff                           # 学术引用元数据
├── requirements.txt                       # Python 依赖清单
├── assets/                                # 脱敏双语示意图与成果展示图
└── skills/
    └── nmr-si-publisher/
        ├── SKILL.md                       # 六阶段门禁主流程说明书
        ├── references/                    # SI排版规范、CDXML/Word规范、Mnova避坑手册、新手准备指南
        ├── resources/                     # 任务配置 Schema 与 8 种常见氘代溶剂峰标准库
        ├── scripts/                       # 模块化 Python 与 MestReNova 无界面脚本套件
        └── examples/ibuprofen_demo/       # 公开开源 600 MHz 布洛芬自测与 5 页全矢量 SI PDF 参考样例
```

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 8. 科研诚信、隐私安全与免责声明

- **本地离线执行**：所有核磁解析、MestReNova 无界面渲染、ChemDraw XML 构建与 Word/PDF 组装均在你的本地电脑执行。（提示：阶段 5 多模态视觉质检时，渲染出的局部预览图会交由你当前 Agent 所调用的大模型后端审阅；处理高度涉密的未发表结构时，请结合所在课题组的数据合规要求选择本地或合规模型。）
- **零编造硬门禁**：一旦检出化学位移、积分比例、碳数或二维相关存在矛盾，流程立即终止并逐条报告，绝不猜测或篡改科学数据。
- **研究者最终审核责任**：本工具用于自动化排版、伪峰过滤与一致性辅助核查；正式投稿或提交学位论文前，所有结构鉴定结论与核磁归属数据的最终准确性仍由研究者本人负责。
- **商标归属**：MestReNova 为 Mestrelab Research S.L. 注册商标，ChemDraw 为 Revvity Signals Software, Inc. 注册商标。本项目为独立开源自动化 Skill，与上述厂商无从属关系。

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 9. 已知局限与后续计划

- [x] Windows ＋ MestReNova 12+ 无界面（`-nogui`）Bruker 1D/2D 全流程自动化
- [x] 多杂原子高对比度彩粗配色（`O`、`N`、`S`、`F`、`Cl`、`Br`、`I`、`P`）与 5 面板 ACS 1996 `.cdxml`
- [x] 2D 外部投影高动态范围定量检测、零截顶保护与程序加视觉双重 QA
- [ ] 纯 Python `.cdxml` 转 `.cdx` 编码器（解除 Mnova 嵌入对 `.cdx` 输入的偏好限制）
- [ ] Varian / Agilent 与 JEOL 原始核磁目录自动识别支持
- [ ] macOS 下 MestReNova 无界面封装适配

<p align="right"><a href="#目录">↑ 返回目录</a></p>

---

## 10. 学术引用与开源协议

本项目采用 [MIT License](./LICENSE) 开源 — Copyright (c) 2026 **CodeWong**。

如果 `nmr-si-publisher` 帮你节省了整理论文 SI 或学位论文核磁图表的时间，欢迎点亮 Star 或按如下格式引用：

```bibtex
@software{codewong_2026_nmr_si_publisher,
  author       = {CodeWong},
  title        = {{nmr-si-publisher}: Publication-Grade Headless NMR Supporting Information and Structure-Assignment Agent Skill},
  year         = {2026},
  version      = {1.4.0},
  license      = {MIT},
  url          = {https://github.com/CodeNewbie88/nmr-si-publisher}
}
```

<p align="right"><a href="#目录">↑ 返回目录</a></p>
