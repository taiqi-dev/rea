# 附录 · 证据与制品入口

[返回目录](../README.md) · [存档与运行对照](saved-and-runtime-cases.md) · [续查清单](open-questions.md)

## 基线身份

历史调查使用 Windows 可执行文件 `win32/BattleBrothers.exe`，版本资源为 `1.5.2.3`，当时安装在 `C:/Software/Steam/steamapps/common/Battle Brothers`。主包 `data/data_001.dat` 是可按 ZIP 目录查找成员的容器，记录长度 1,327,562,516 字节，目录有 9,104 个成员，其中 3,104 个 `.cnut`。早期局部调查解析 172 个 Squirrel 成员和 6 个前端 JavaScript 成员。数值专题另有覆盖 435 个脚本成员的定向取证，纳入 50 个合同模板和 101 个出身脚本（含基类）。两组覆盖有交集。

中文覆盖包 `data/zdata_cn.zip` 记录长度 20,478,209 字节。合同管理器、招募刷新和强盗清剿的选定分支在同名覆盖中指令一致。市场补货的调用归属有差异，护送运行状态另有强制设置世界速度的分支。启动时的实际覆盖顺序和 DLC 激活组合仍待观测。部分存档格式为 64、65，另有历史运行日志标记 `1.5.1.7`。日志版本与本机可执行文件版本分别保留。

## 证据怎么读

| 形式               | 可以回答的问题                                 | 续查位置                                                                                    |
| ------------------ | ---------------------------------------------- | ------------------------------------------------------------------------------------------- |
| 原包成员与指令     | 哪个对象读写什么值，条件、计算和出口在哪里     | `data_001.dat!<成员路径>`，附闭包名、索引或解压后成员的字节范围。区间末端不含               |
| 存档字段和报价回放 | 已保存的对象与余额是什么，指定输入产生什么报价 | 同章列出的日期、合同 ID、城镇或候选人与操作数。保存的报价文字与实际支付字段分别使用         |
| 原版入口运行       | 指定副本在输入后实际改了什么                   | 样本的前置状态、控制条件、确认前后读数和 `Not Run` 项。受控位置或战斗结果输入只覆盖相应分支 |
| 历史公开资料       | 文件格式、早期公开设计和术语从哪里来           | 开发者旧文和工具格式参考。具体行为还需用对应发行包定位                                      |
| 独立设计           | 自己的系统采用什么所有权、状态和验收           | 自研篇与构造算例。参数由项目另定                                                            |

历史调查按 ZIP 成员与 Squirrel 字节码离线取证。指令偏移使用解压后成员坐标，闭包标记、字段长度、操作码和跳转目标有结构校验。实测记录来自隔离安装和战役副本，本书未生成 REA Evidence ID；本次整理沿用历史测量，未启动游戏重测。 [原专题归属](source-index.md)

## 复查入口

1. 选用自己有权读取的发行包，核对可执行文件版本、归档成员和准备测试的 DLC。历史安装路径和旧运行目录是来源记录，复查时应明确填写手边的归档路径。
2. 从章节末尾的成员和闭包回查。先列成员、再确定闭包区间，最后回读有争议的指令与调用者。`closure_probe.py` 接受显式归档路径，只读列出索引、指令或选定前端文本。 [Squirrel 成员查看工具](../../tools/closure_probe.py)
3. 要比较存档时，用章节记录的日期、对象 ID、关键输入和确认阶段重建最小样本。`runtime5`、`runtime6`、`runtime7` 只标识历史试验批次。阅读和复查从书中的配置、存档字段、程序入口和结果边界开始。 [存档与运行对照](saved-and-runtime-cases.md) · [异常合同与撤退](../07-disruption-and-escort.md)

```powershell
$bbArchive = 'D:/Games/Battle Brothers/data/data_001.dat'
python -I -B docs/studies/battle-brothers/tools/closure_probe.py list 'contract_manager\.cnut$' --archive $bbArchive
python -I -B docs/studies/battle-brothers/tools/closure_probe.py index 'contract_manager\.cnut$' 'finishActiveContract' --archive $bbArchive
```

Squirrel 文件格式和操作码的历史参照保留了公开出处。 [Battle Brothers 文件格式](https://adammil.net/blog/v133_Battle_Brothers_mod_kit.html) · [Squirrel 对象读取](https://github.com/albertodemichelis/squirrel/blob/master/squirrel/sqobject.cpp) · [Squirrel VM](https://github.com/albertodemichelis/squirrel/blob/master/squirrel/sqvm.cpp)

官方旧文提供世界地图、合同和危机的设计背景。 [世界地图更新](https://battlebrothersgame.com/worldmap-update-released/) · [合同和城镇状况](https://battlebrothersgame.com/dev-blog-95-contract-changes/) · [后期危机](https://battlebrothersgame.com/dev-blog-92-late-game-crises/)
