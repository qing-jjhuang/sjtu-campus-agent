# 交我同行

面向上海交通大学学生的本地学业与生涯助手。学生可以查询选课、考试和 PRP 通知，核对摘要与原文，补充个人条件，并将建议加入行动清单。项目是 NLP 课程原型，使用 2026 年 12 月的静态资料，不能替代个人教务系统或学院认定。

## 快速启动

推荐 Python 3.12。Windows PowerShell 示例，首次安装依赖与下载模型需联网。默认关闭在线生成，不需要 API 密钥。

~~~powershell
git clone https://github.com/qing-jjhuang/sjtu-campus-agent.git
cd sjtu-campus-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-nlp.txt
.\.venv\Scripts\python.exe -X utf8 scripts/fetch_models.py
.\.venv\Scripts\python.exe -X utf8 run_agent.py --open
~~~

macOS 或 Linux 使用 python3 创建虚拟环境，后续将解释器路径换为 .venv/bin/python。服务仅监听 http://127.0.0.1:8765/ 。按 Ctrl+C 停止。再次启动可双击 start_agent.cmd。若只需体验基础页面，可跳过权重下载，检索会回退到词面匹配。完整实验要求两个量化模型均通过校验。网络中断时重新运行下载脚本即可续传。

1. 勾选「仅本地检索」，问「通核在海选时最多能选几门？」。展开 S1 看适用学期和原文入口，再打开「NLP 分析」核对同义扩展、排名和匹配句。通知过期后请用固定日期评测复现。
2. 新建对话，问「我是２５级数院的学生，每周两个半小时，想做ＰＲＰ。」。检查「我的背景」里的学院、年级和时间，追问「那改成每周 5 小时呢？」。
3. 点击建议任务或手动添加任务，勾选完成并刷新。新对话使用新的会话，旧记录仍保存在本机。

## 结构与数据范围

- campus_agent/language.py 和 agent.py 负责中文规范化、槽位、规则与字符 SVM 路由、多轮追问和计划。
- knowledge.py 与 retrieval.py 先核对适用范围，再用 BM25 和 BGE 召回，以 RRF 融合、交叉编码器重排并去冗余。详见 [NLP 方法](NLP.md)。
- server.py 和 web/ 提供回环 HTTP 服务与中文网页。store.py 在本地 SQLite 保存会话、任务与笔记。
- data/ 包含 9 份校方资料的 23 条人工摘要与原文链接、117 条意图训练句、48 道开发题和 72 道留出题。摘要并未覆盖所有学院、规则和例外。资料有有效期，网页用实际日期。
- 校方依据标为 S，个人经验标为 E。仓库不含水源笔记、索引、登录信息、数据库或模型权重。水源查询与案例追问仅在本机处理，空库不会给出真实经验。可在侧栏手动添加获准使用的脱敏笔记，笔记在本机各会话间共用。应用不抓取论坛。

## 复现实验

~~~powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_nlp.py
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_nlp.py --holdout
.\.venv\Scripts\python.exe -X utf8 scripts/benchmark.py
~~~

评测固定为 2026-12-17、2025 级，使用临时会话。44 项测试覆盖对话、否定、资料过期、引用校验、经验隔离与本地接口等。缺模型时部分测试会跳过。离线评测采用同一开发者编写的题目，仅衡量路由和证据检索。真实用户试用须另行执行。

| 留出集方法 | 首条命中（46 题） | 无依据时未返回校方片段（26 题） |
|---|---:|---:|
| 双字基线 | 34 | 18 |
| 重排与阈值 | 42 | 17 |
| 完整离线流程 | 38 | 21 |

主意图准确率从单用 SVM 的 77.8% 提升到组合路由的 86.1%。参阅[开发报告](output/nlp-evaluation.md)、[留出报告](output/nlp-holdout.md)、[响应时间](output/latency.md)和[试用方案](docs/usability.md)。这些指标不能直接推断生成答案质量或用户满意度。

## 可选在线生成

将 .env.example 复制为 .env，设置 AGENT_LLM_ENABLED=true 和本人的 CHATANYWHERE_API_KEY，然后重启。Windows 也可用 scripts/configure_key.py 在本机加密保存密钥。环境变量优先。在线模式可能收费，会向 ChatAnywhere 发送问题、必要的对话上下文与背景、相关公开政策摘要和计划状态。请勿输入个人身份信息、密钥或私人帖子。切换模式前建议新建对话。生成失败或引用校验异常时系统可回退到本地。不要把 .env 或 runtime/ 上传到仓库。

## 维护资料

按 data/knowledge/ 的 JSONL 示例准备有权限使用的资料，用 python scripts/import_knowledge.py path/to/approved.jsonl --name approved 导入，重启服务。id 必须唯一，colleges 与 cohorts 限定对象，supersedes 指向旧条目。资料更新会改变实验结果，请用原始版本复现。
