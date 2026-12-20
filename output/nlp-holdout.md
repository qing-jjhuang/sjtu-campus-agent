# 校园问答 NLP 留出集实验

以 2026-12-17 为适用日期，统一设为 2025 级，使用本机校方摘要。46 道有依据问题，26 道缺少适用依据的问题。题目根据资料编写，已排除与意图训练句完全相同的问法。没有读取水源、用户记录或调用在线服务。
留出题在本版算法确定后编写，已排除与开发集完全重复的问题。由同一开发者设计，存在相似问法，未经过真实学生独立标注。

## 检索消融

前五行单独测检索器，跳过意图过滤。最后一行逐题新建临时会话，使用网页相同的离线路由。前三项仅计有依据的问题，命中任一标注即得分，MRR@3 取首个正确名次的倒数均值。最后一列统计无依据题中没有返回任何校方片段的比例。纯排序方法没有拒答阈值。未评估生成回答的正确性。

| 方法 | Hit@1 | Hit@3 | MRR@3 | 无依据时拒答 |
|---|---:|---:|---:|---:|
| 原双字检索 | 73.9% | 78.3% | 0.761 | 69.2% |
| 分词与双字 BM25 + 扩展 | 84.8% | 95.7% | 0.895 | 15.4% |
| BGE 余弦 | 80.4% | 97.8% | 0.877 | 0.0% |
| 双路 RRF | 87.0% | 97.8% | 0.920 | 0.0% |
| RRF + 重排、去冗余与拒答 | 91.3% | 91.3% | 0.913 | 65.4% |
| 网页同款路由 + 完整检索 | 82.6% | 82.6% | 0.826 | 80.8% |

## 单轮主意图

117 条训练句，10 类。规则优先，未命中时根据分类间隔补充，未判定按其他类计。

| 方法 | 准确率 | 宏平均 F1 |
|---|---:|---:|
| 字符 TF-IDF + LinearSVC | 77.8% | 0.764 |
| 规则与分类器 | 86.1% | 0.808 |

## 逐题核查

下表给出路由前后的前三条，空白项以短横线表示。开发时已根据错例调整规则，最终性能需另用未参与开发的学生问题验证。

| 问题 | 标注意图 / 路由 | 标注片段 | 未加路由 | 加入路由 |
|---|---|---|---|---|
| 在预演系统里我已经有课表了，后面还要操作吗 | 选课 / 培养 | spring27-pre | - | - |
| 一个班报名人数超出容量，海选靠拼网速还是抽签 | 选课 / 选课 | spring27-pre | spring27-pre | spring27-pre |
| 我能在十二月二十号晚上参加海选吗 | 选课 / 选课 | spring27-pre | spring27-pre | spring27-pre |
| 抢选能跨到元旦之后吗 | 选课 / 选课 | spring27-time | spring27-time | spring27-time |
| 春季选课哪段时间只能往课表里加不能删 | 选课 / 选课 | spring27-time | spring27-time, spring27-pre, spring27-retake | spring27-time, spring27-pre, spring27-retake |
| 十二月三十号下午抢选系统一直开着吗 | 选课 / 选课 | spring27-time | spring27-time, spring27-core, spring27-quota | spring27-time, spring27-core, spring27-quota |
| 同一轮能不能先占两门通识核心课程的位置 | 选课 / 选课 | spring27-core | spring27-core | spring27-core |
| 学长的通核模块和我系统里不一样该信哪个 | 选课 / 选课 | spring27-core | spring27-core | spring27-core |
| 想上的基础课一到抢选就没位置了，找哪个办公室沟通 | 选课 / 选课 | spring27-quota | spring27-quota, spring27-time | spring27-quota, spring27-time |
| 谁能帮忙处理选不上课的问题，有咨询电话么 | 选课 / 选课 | spring27-quota | spring27-quota | spring27-quota |
| 已经拿到辅修资格了，我什么时候才能开始加课程 | 选课 / 选课 | spring27-minor | spring27-minor, spring27-retake, spring27-quota | spring27-minor, spring27-retake, spring27-quota |
| 主辅标错了，事后交我办能受理调整吗 | 选课 / 其他 | spring27-minor | spring27-minor | - |
| 本科二年级能把三门已经合格的科目全刷一遍吗 | 选课 / 科研 | spring27-retake | spring27-retake | - |
| 刷分名额用光后还能继续报已通过的课程不 | 选课 / 选课 | spring27-retake | spring27-retake, spring27-quota | spring27-retake, spring27-quota |
| 综合英语选两遍同一门课能凑够那四分嘛 | 选课 / 选课 | spring27-english | spring27-english, spring27-core | spring27-english, spring27-core, spring27-retake |
| 一门个性化英语算几个学分呀 | 选课 / 选课 | spring27-english | spring27-english | spring27-english |
| 海选截止前一小时才付清欠费来得及吗 | 选课 / 选课 | spring27-fee | spring27-fee, spring27-pre | spring27-fee, spring27-pre |
| 系统提示未完成课程评价会不会卡住我下学期的选课 | 选课 / 选课 | spring27-fee | spring27-retake, spring27-quota | spring27-retake, spring27-quota, spring27-time |
| 监考老师一般要求开考前几分钟到 | 考场 / 考场 | final26-entry,exam-entry-2021 | exam-entry-2021, final26-entry, exam-device-2021 | exam-entry-2021, final26-entry, exam-device-2021 |
| 卡上照片磨花了，拿身份证原件去期末行不行 | 考场 / 考场 | final26-entry | final26-entry | final26-entry |
| 晚到了十六分钟还给考吗 | 考场 / 考场 | final26-entry,exam-entry-2021 | exam-entry-2021, final26-entry | exam-entry-2021, final26-entry |
| 跑到了另一间教室，马上就要开考我该先找谁 | 考场 / 其他 | exam-entry-2021 | - | - |
| 交我办哪个栏目可以看到每门课的考场分配 | 考场 / 考场 | final26-time | final26-time, exam-device-2021, exam-entry-2021 | final26-time, exam-entry-2021, final26-entry |
| 一月十号是不是还在这学期的期末考试期间 | 考场 / 考场 | final26-time | final26-time, defer-2026-grade, exam-entry-2021 | final26-time, exam-entry-2021, exam-device-2021 |
| 允许翻书是不是就意味着也能上网搜题 | 考场 / 选课 | exam-device-2021 | - | - |
| 有编程功能的计算器在考试时允许使用吗 | 考场 / 其他 | exam-device-2021 | exam-device-2021, exam-entry-2021, defer-2026-grade | - |
| 手机在考场里调成静音就可以了吧 | 考场 / 考场 | exam-device-2021 | exam-device-2021, final26-entry, exam-entry-2021 | exam-device-2021, exam-entry-2021, final26-entry |
| 小白问下大四还属于PRP主要招收的年级吗 | 科研 / 科研 | prp-rules | prp-rules, prp-51 | prp-rules, prp-51 |
| 已经跟了一个prp课题，还可以选另一个老师的项目吗 | 科研 / 科研 | prp-rules | prp-rules, prp-51 | prp-rules, prp-51 |
| 以前退出过本科生研究计划会影响以后报名吗 | 科研 / 科研 | prp-rules | prp-rules, defer-2026-scope, prp-51 | prp-rules, prp-51 |
| 学生网上选好科研项目就自动入选了吗 | 科研 / 科研 | prp-rules | prp-rules | prp-rules |
| 最近一批PRP最早哪一天能开始选导师的项目 | 科研 / 科研 | prp-51 | prp-51, prp-rules | prp-51, prp-rules |
| 我错过第一轮学生选项，新学期开学还有机会吗 | 科研 / 其他 | prp-51 | prp-51 | - |
| 在校医院看病，病假单只覆盖到期末考前一天行不行 | 缓考 / 缓考 | defer-docs | defer-docs | defer-docs, defer-2026-scope, defer-2026-process |
| 学校派我去参赛，缓考需要主办单位提供啥 | 缓考 / 缓考 | defer-docs | defer-docs, defer-2026-scope, defer-2026-process | defer-docs, defer-2026-process, defer-2026-scope |
| 考研期间有六场主修期末考试，能不能申请三门缓考 | 缓考 / 缓考 | defer-docs | defer-docs, defer-2026-scope, defer-2026-process | defer-docs, defer-2026-scope, defer-2026-process |
| 缓考会影响按时毕业的话教务处能批准吗 | 缓考 / 缓考 | defer-2026-scope | defer-2026-scope, defer-2026-process, defer-docs | defer-2026-scope, defer-2026-process, defer-docs |
| 重修免修考遇上紧急情况可以申请延期考试不 | 缓考 / 缓考 | defer-2026-scope | defer-2026-scope, defer-2026-grade, defer-2026-process | defer-2026-scope, defer-2026-grade, defer-docs |
| 什么样的突发事件可以作为缓考理由 | 缓考 / 缓考 | defer-2026-scope | defer-2026-scope, defer-2026-process, defer-docs | defer-2026-scope, defer-2026-process, defer-docs |
| 批下来的缓考是不是自己点一下就能取消 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-2026-grade, defer-2026-scope | defer-2026-process, defer-2026-grade, defer-2026-scope |
| 缓考是先交给教学秘书再由学校批吗 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-2026-grade, defer-2026-scope | defer-2026-process, defer-2026-grade, defer-2026-scope |
| 我正在考试突发不适，能不能让辅导员代我办缓考 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-docs, defer-2026-scope | defer-2026-process, defer-docs, defer-2026-scope |
| 要办缓考是在交我办还是教学信息服务网交材料 | 缓考 / 缓考 | defer-2026-process | defer-2026-process, defer-docs, defer-2026-scope | defer-2026-process, defer-docs, defer-2026-grade |
| 办完缓考原来那个学期的成绩单会怎么显示 | 缓考 / 缓考 | defer-2026-grade | defer-2026-grade, defer-2026-scope, defer-2026-process | defer-2026-grade, defer-2026-scope, defer-2026-process |
| 一般获批缓考以后要等多久才有下一次考试 | 缓考 / 缓考 | defer-2026-grade | defer-2026-grade, defer-2026-process, defer-docs | defer-2026-grade, defer-2026-process, defer-docs |
| 实践类教学如果没有安排统一考试，缓考后怎么处理 | 缓考 / 缓考 | defer-2026-grade | defer-2026-grade, defer-2026-process, defer-2026-scope | defer-2026-grade, defer-2026-process, defer-2026-scope |
| 2025年春季那次选课的抢选是哪天开始的 | 选课 / 选课 | - | - | - |
| 今年秋季第三轮退课通道还开着么 | 选课 / 选课 | - | - | - |
| 哪门通识课老师给分最高 | 选课 / 选课 | - | spring27-core | spring27-core |
| 辅修计算机每学年额外收多少钱 | 选课 / 选课 | - | spring27-minor | spring27-minor |
| 期末考试不及格以后补考报名费是多少 | 考场 / 考场 | - | defer-2026-grade, exam-entry-2021, final26-time | exam-entry-2021, final26-time, exam-device-2021 |
| 考试的时候提前交卷最早是开考多久后 | 考场 / 考场 | - | final26-entry, exam-entry-2021, defer-2026-process | final26-entry, exam-entry-2021, exam-device-2021 |
| PRP项目结题后发多少奖金 | 科研 / 科研 | - | prp-rules, prp-51 | prp-rules, prp-51 |
| 有哪些做自然语言处理的导师今年招人 | 科研 / 科研 | - | - | - |
| 船建学院大二应该把哪些必修课上完 | 培养 / 培养 | - | - | - |
| 我的专业还差几分可以申请毕业 | 培养 / 培养 | - | defer-2026-scope, defer-2026-process | - |
| 软件学院的数据结构要求先上哪门数学课 | 培养 / 培养 | - | - | - |
| 下个学年转入安泰的面试具体是哪天 | 转专业 / 实习 | - | - | - |
| 错过今年转专业报名了还能用上次的入口补报吗 | 转专业 / 转专业 | - | - | - |
| 非学位课程的认定今天还可以提交不 | 转专业 / 转专业 | - | defer-2026-process | - |
| 推免的综合排名会不会计入体育成绩 | 升学 / 升学 | - | defer-2026-grade | - |
| 怎么跟夏令营的老师约线上交流 | 升学 / 其他 | - | - | - |
| 简历里怎么讲没有上线的课程项目 | 实习 / 实习 | - | - | - |
| 寒假能去外地公司做全职实习吗 | 实习 / 实习 | - | - | - |
| 每天只有半小时怎么坚持学英语 | 规划 / 其他 | - | - | - |
| 能给我安排一个从高数到线代的复习顺序吗 | 规划 / 规划 | - | - | - |
| 校内地图从哪里能下载 | 其他 / 其他 | - | - | - |
| 去闵行体育馆打羽毛球要预约么 | 其他 / 其他 | - | - | - |
| 校园卡食堂消费流水在哪里查 | 其他 / 其他 | - | final26-entry | - |
| 图书馆借书逾期要罚多少钱 | 其他 / 其他 | - | - | - |
| 怎么连宿舍的无线网络 | 其他 / 其他 | - | - | - |
| 打印店今天还开门吗 | 其他 / 其他 | - | - | - |
