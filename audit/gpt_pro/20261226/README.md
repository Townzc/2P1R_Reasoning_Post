# 文献核查交接：遍数、学习率与重复数据

核查日期：2026-12-26（America/Los_Angeles）。本页供 Codex 接续阅读；完整原文表与限定条件在 Obsidian 笔记。用户授权本次文献核查与文档提交；未运行训练或评测，未复算用户提供的初步数值。

## 结论

| 用户主张 | 核查判断 | 最接近先例与必须保留的区别 |
|---|---|---|
| 1. 背题前用累计 LR 交换步数与 LR、预测准确率 | 部分有先例 | Luo ICLR2025 §3.1 已做 LR-sum matching；Tissue NeurIPS2025 也用累计 LR。它们预测预训练 loss 并保留退火项；当前短解全参 SFT 的跨 horizon accuracy 预测是更窄的贡献候选。 |
| 2. CE≈0.1 后退化 | 部分有先例 | **Kang ICML2025 Fig11 的逐题记忆阈值可换算为 CE≈0.1003**；不等于全训练集平均 loss 的退化起点。Kopiczko 的记忆指标饱和配置既有平台也有退化；不能说背题必然有害。 |
| 3. 背题前 fresh/repeat 每步接近 | 部分有先例，定性机制已有强前置 | Deep Bootstrap ICLR2021 已匹配 optimizer、LR、batch、steps 比较收敛前新旧数据，且附录有 Adam。数学 Instruct SFT 的硬准确率是不同验证范围；“新题唯一作用是延迟背题”证据不足。 |
| 4. 重复收益随 LR 变号，独立调 LR 后差距消失 | 部分有先例 | Ren COLM2026 有 LR/遍数/日程交互；没有查到逐遍数独立 validation 选 LR 后得到用户所述等价结论的明确先例。 |

## 最容易引用错的证据

| 文献 | 已核对结果 | 不能改写成 |
|---|---|---|
| Kopiczko COLM2026，§2.2 / AppA | 每模型在51,200例×1遍按benchmark accuracy选LR，随后沿用；没有查到LR×epoch结果表 | 已为每个遍数公平重调LR；Table4不同运行是单条纵向记忆曲线 |
| Ren COLM2026，Tables36/39 | 16遍constant-LR轨迹内，step640→1280的AIME24：5e-5为64.0→64.7；1e-4为49.7→37.0 | 独立8遍和16遍各自验证集选LR的结果；+0.7pp有统计显著性 |
| Kang ICML2025，AppB / Fig11 | 真正运行1/3/6遍×多个LR；Fig11的log(log(p))=-2.30可换算为逐样本CE约.1003 | 没做过LR×epochs；或全局CE<.1后accuracy必降 |
| Muennighoff NeurIPS2023，AppQ/S | 重复主比较共用peak2e-4；Q已提出LR可能改变重复收益递减时机 | 完全没调过任何超参；或已经实证逐遍数重调后的结论 |
| Xue NeurIPS2023，AppJ/Table6 | 共用Adafactor .01、batch128、Square Root Decay (0.8) | Adam；或将dropout搜索视为逐遍数LR搜索 |
| DART-Math NeurIPS2024，AppB.1 / 官方卡 | 主要在MMIQC1遍后选LR；Llama3采用1遍而非3遍；70B另按规模关系推定 | 每个遍数都独立选LR；或所有模型都跑过六点LR网格 |

## 完整笔记（固定提交链接）

- [75-SFT-Epoch-LR-Claims-Audit.md](https://github.com/Townzc/Obsidian-Vault/blob/6e77d41f026b50a0165a1bff852d871572310a76/%E4%BA%A4%E6%8D%A2%E8%AF%BE%E7%A8%8B/cs294-288/Papers/75-SFT-Epoch-LR-Claims-Audit.md)
- [76-SFT-Epoch-LR-Evidence-Matrix.md](https://github.com/Townzc/Obsidian-Vault/blob/6e77d41f026b50a0165a1bff852d871572310a76/%E4%BA%A4%E6%8D%A2%E8%AF%BE%E7%A8%8B/cs294-288/Papers/76-SFT-Epoch-LR-Evidence-Matrix.md)
- [77-Cumulative-LR-Bootstrap-and-Counterevidence.md](https://github.com/Townzc/Obsidian-Vault/blob/6e77d41f026b50a0165a1bff852d871572310a76/%E4%BA%A4%E6%8D%A2%E8%AF%BE%E7%A8%8B/cs294-288/Papers/77-Cumulative-LR-Bootstrap-and-Counterevidence.md)

Obsidian 提交：`6e77d41f026b50a0165a1bff852d871572310a76`，分支 `main`；编号经远端确认续接74，新增75–77。75给四项结论与三篇审稿前置；76给SFT逐篇配置、英文短引及Ren/Kopiczko数字；77给预训练、理论、反方向证据和读取范围。正文原始来源都可从各表直接打开。

## Codex 接续时保留的口径

- 用户的0.9pp等初步结果未在本轮复算；不要把文献审核写成实验结果复现。
- 精确记录每次optimizer更新使用的LR和累计和；长run中点不同于独立短run完成cosine衰减后的终点。
- 区分共用LR、单预算选LR、交叉网格、逐epoch验证集选LR四种程序；明确每项选择用的split。
- 区分逐题CE、全体token平均CE、训练题自由生成准确率与轨迹复制；0.1数值不是新出现的通用定律。
- “接近／未检测到差异”不能直接升级为统计等价；八个checkpoint对照不自动是八个独立训练重复。
- 主张范围和反方向证据已经写入笔记；本交接不修改冻结协议，也不启动新实验。
