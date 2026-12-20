# 校园问答 NLP 开发集实验

以 2026-12-17 为适用日期，统一设为 2025 级，使用本机校方摘要。34 道有依据问题，14 道缺少适用依据的问题。题目根据资料编写，已排除与意图训练句完全相同的问法。没有读取水源、用户记录或调用在线服务。
开发题用于调试，不能作为独立测试结果。

## 检索消融

前五行单独测检索器，跳过意图过滤。最后一行逐题新建临时会话，使用网页相同的离线路由。前三项仅计有依据的问题，命中任一标注即得分，MRR@3 取首个正确名次的倒数均值。最后一列统计无依据题中没有返回任何校方片段的比例。纯排序方法没有拒答阈值。未评估生成回答的正确性。

| 方法 | Hit@1 | Hit@3 | MRR@3 | 无依据时拒答 |
|---|---:|---:|---:|---:|
| 原双字检索 | 82.4% | 82.4% | 0.824 | 78.6% |
| 分词与双字 BM25 + 扩展 | 88.2% | 100.0% | 0.941 | 14.3% |
| BGE 余弦 | 94.1% | 100.0% | 0.971 | 0.0% |
| 双路 RRF | 94.1% | 100.0% | 0.971 | 0.0% |
| RRF + 重排、去冗余与拒答 | 100.0% | 100.0% | 1.000 | 71.4% |
| 网页同款路由 + 完整检索 | 100.0% | 100.0% | 1.000 | 100.0% |

## 单轮主意图

117 条训练句，10 类。规则优先，未命中时根据分类间隔补充，未判定按其他类计。

| 方法 | 准确率 | 宏平均 F1 |
|---|---:|---:|
| 字符 TF-IDF + LinearSVC | 91.7% | 0.895 |
| 规则与分类器 | 100.0% | 1.000 |

## 逐题核查

下表给出路由前后的前三条，空白项以短横线表示。开发时已根据错例调整规则，最终性能需另用未参与开发的学生问题验证。

| 问题 | 标注意图 / 路由 | 标注片段 | 未加路由 | 加入路由 |
|---|---|---|---|---|
| 在海选第一秒提交是不是更容易中签 | 选课 / 选课 | spring27-pre | spring27-pre | spring27-pre |
| 试选成功后正式阶段要重新选吗 | 选课 / 选课 | spring27-pre | spring27-pre, spring27-retake | spring27-pre, spring27-retake |
| 抢选中间有暂停的时段吗 | 选课 / 选课 | spring27-time | spring27-time, spring27-pre | spring27-time, spring27-pre |
| 第三轮最后半天还能把课退掉吗 | 选课 / 选课 | spring27-time | spring27-time | spring27-time, spring27-pre |
| 通核在海选阶段的数量上限是多少 | 选课 / 选课 | spring27-core | spring27-core, spring27-pre | spring27-core, spring27-pre |
| 通识核心课在哪个模块算按谁的培养计划 | 选课 / 选课 | spring27-core | spring27-core | spring27-core |
| 必修大课已经满员了可以找谁问加名额 | 选课 / 选课 | spring27-quota | spring27-quota, spring27-retake | spring27-quota, spring27-retake |
| 二专的课误放在主修里可以改标记吗 | 选课 / 选课 | spring27-minor | spring27-minor | spring27-minor |
| 辅修录取以后从哪个入口选课 | 选课 / 选课 | spring27-minor | spring27-minor, spring27-retake, spring27-pre | spring27-minor, spring27-retake, spring27-pre |
| 25级想把及格的课再修一遍能修几门 | 选课 / 选课 | spring27-retake | spring27-retake, spring27-english, defer-2026-grade | spring27-retake, spring27-english |
| 在哪里看我还剩多少重修额度 | 选课 / 选课 | spring27-retake | spring27-retake, defer-2026-grade | spring27-retake |
| 个性化英语要修满多少学分才行 | 选课 / 选课 | spring27-english | spring27-english | spring27-english |
| 刚交完学费系统多久才允许海选 | 选课 / 选课 | spring27-fee | spring27-fee, spring27-pre, spring27-core | spring27-fee, spring27-pre |
| 这学期忘了评教会影响下次选课吗 | 选课 / 选课 | spring27-fee | spring27-fee, spring27-pre | spring27-fee, spring27-pre, spring27-time |
| 超过开考时间一刻钟还有资格进场吗 | 考场 / 考场 | final26-entry,exam-entry-2021 | final26-entry, exam-entry-2021 | final26-entry, exam-entry-2021 |
| 参加期末要带哪几种身份证明 | 考场 / 考场 | final26-entry,exam-entry-2021 | final26-entry, exam-entry-2021 | final26-entry, exam-entry-2021 |
| 我把考试教室记错了该联系哪位老师 | 考场 / 考场 | exam-entry-2021 | exam-entry-2021, final26-entry, defer-2026-grade | exam-entry-2021, final26-entry, exam-device-2021 |
| 期末具体在哪栋楼考要从哪查 | 考场 / 考场 | final26-time | final26-time | final26-time |
| 这个学期的考试周总共持续多久 | 考场 / 考场 | final26-time | final26-time, prp-51, exam-entry-2021 | final26-time, exam-entry-2021, exam-device-2021 |
| 开卷考试可以拿笔记本电脑查东西吗 | 考场 / 考场 | exam-device-2021 | exam-device-2021, exam-entry-2021, defer-2026-grade | exam-device-2021, exam-entry-2021 |
| 开考之前随身的手机要怎样处理 | 考场 / 考场 | exam-device-2021 | exam-device-2021, exam-entry-2021 | exam-device-2021, exam-entry-2021, final26-entry |
| 本科一年级有资格参加PRP吗 | 科研 / 科研 | prp-rules | prp-rules, prp-51, defer-2026-scope | prp-rules, prp-51 |
| 之前中止过项目还允许再报prp么 | 科研 / 科研 | prp-rules | prp-rules, prp-51 | prp-rules, prp-51 |
| 本科生研究计划能同时参加两个吗 | 科研 / 科研 | prp-rules | prp-rules, prp-51 | prp-rules, prp-51 |
| 第51期PRP导师确认学生的时间段 | 科研 / 科研 | prp-51 | prp-51, prp-rules | prp-51, prp-rules |
| PRP第二轮学生选项是哪几周 | 科研 / 科研 | prp-51 | prp-51, prp-rules | prp-51, prp-rules |
| 申请缓考的病假证明需要什么级别的医院出具 | 缓考 / 缓考 | defer-docs | defer-docs, defer-2026-process, defer-2026-scope | defer-docs, defer-2026-process, defer-2026-scope |
| 毕业班准备考研最多能申请几门缓考 | 缓考 / 缓考 | defer-docs | defer-docs, defer-2026-scope, defer-2026-grade | defer-docs, defer-2026-scope, defer-2026-grade |
| 过程性考试在缓考范围内吗 | 缓考 / 缓考 | defer-2026-scope | defer-2026-scope, defer-2026-grade, defer-docs | defer-2026-scope, defer-2026-grade, defer-2026-process |
| 通选课能办延考么 | 缓考 / 缓考 | defer-2026-scope | defer-2026-scope, defer-2026-grade, spring27-core | defer-2026-scope, defer-2026-process, defer-2026-grade |
| 考试都结束了还能补交缓考手续吗 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-2026-grade, defer-2026-scope | defer-2026-process, defer-2026-grade, defer-2026-scope |
| 临时出了意外来不及在网上申请缓考怎么办 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-2026-scope, defer-docs | defer-2026-process, defer-2026-scope, defer-docs |
| 缓考通过后分数算到哪个学期 | 缓考 / 缓考 | defer-2026-grade | defer-2026-grade, final26-time, defer-2026-scope | defer-2026-grade, defer-2026-scope, defer-2026-process |
| 体育课申请缓考后还得重新修读吗 | 缓考 / 缓考 | defer-2026-grade | defer-2026-grade, defer-2026-scope, defer-2026-process | defer-2026-grade, defer-2026-scope, defer-2026-process |
| 计算机学院本科毕业总学分是多少 | 培养 / 培养 | - | - | - |
| 想查自己专业的先修关系图 | 培养 / 培养 | - | - | - |
| 现在还可以申请转专业吗 | 转专业 / 转专业 | - | defer-2026-scope, defer-2026-process | - |
| 今年退出双学位的非学位认定窗口还开着吗 | 转专业 / 转专业 | - | - | - |
| 没有项目背景怎么准备暑期实习 | 实习 / 实习 | - | - | - |
| 第一次投简历有什么注意事项 | 实习 / 实习 | - | - | - |
| 跨保时要不要提前给导师发邮件 | 升学 / 升学 | - | - | - |
| 申请直博需要准备什么材料 | 升学 / 升学 | - | defer-2026-process | - |
| 怎样分配一周的自习时间 | 规划 / 规划 | - | - | - |
| 帮我定一下期末复习计划 | 规划 / 规划 | - | final26-time | - |
| 闵行校区食堂几点停止供应早饭 | 其他 / 其他 | - | - | - |
| 下雨天校车正常运行吗 | 其他 / 其他 | - | - | - |
| 怎么补办丢失的校园卡 | 其他 / 其他 | - | final26-entry | - |
| 宿舍宽带故障如何报修 | 其他 / 其他 | - | - | - |
