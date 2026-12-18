# OpenVideoMaker 重启补充任务 · 音视频生成与人机接力

2026-12-18 · 追加给正在工作的本地 Astra。分支、权限和独立 OVM 标志见根目录 [AGENTS.md](../../AGENTS.md)。第一部分可直接作为任务指令，第二部分提供调研证据与待验证假设。

## 一、给本地 Astra 的补充指令

继续当前 OVM 重启任务，保留已完成的有效工作。将本补充写入当前计划和后续交接记录。若已进入开发，先检查哪些决策会锁死以下能力，处理这些依赖后继续，不重跑无关调研。上份任务书中“Agent 优先”在生成环节要作以下修正。

**视频制作人和 Agent 都是直接使用者。人可以独立完成核心生成任务，也可以随时委托其中一段，再亲手接管。** 允许人继续使用已经习惯的创作 App。先研究什么操作最省心，再决定把什么做进 OVM。人不必学模型调用参数，Agent 不必模拟鼠标去操作每个控件。两者需要认得同一镜头、同一句配音、同一个候选和同一个已确认版本。

### 1. 先补研究，再更新研发与评测计划

优先核实执行日最新发布、真实开放范围、官方接口、竞品源码和当前社区反馈。在文末证据以外主动找更新的来源及反例。把用户能在 App 里做到、开发者能走 API 做到、当前宿主能实际调用、已有结果能否回到原工程分开记录。日期、账号、地区、套餐、模型版本都可能改变结论。

对一条实拍补镜、一条多镜头原创短片、一条配音或音乐驱动的视频，分别还原从第一次表达意图到第二轮返修的操作顺序。观察新手、熟练剪辑师、声音创作者和批量生产者何时愿意让 AI 决定，何时想自己拖、画、录、听或直接选。记录点击、等待、重复描述、切换应用、找回旧版本、无效生成和实际费用。把亲测、可验证文档、用户自述和你的假设分级。没有真人数据就标明舒适度未知。

覆盖脚本与分镜、角色和场景参考、静帧与关键帧、文生和图生视频、音频驱动画面、音画联合生成、视频续接与局部重拍、配音和台词、口型和翻译、拟音与环境声、音乐和分轨、字幕混音、剪辑软件交接及二次返修。调研范围不等于首版功能清单。

### 2. 按创作者手上的东西设计入口

先验证以下交互，允许证据推翻。不要把每个环节都包装成对话，也不要要求用户依次填完一套表格。

- **已知道要生成什么**。拖入参考，写一句要求，沿用最近的模型、规格与数量，直接生成。可明选模型、查看实际提交内容、关闭自动改写、复制上次参数后只改一项。只做一次明确动作时不要求额外调用规划模型。需要创意探索时再委托 Agent 提案、拆镜或批量执行。
- **手上有角色图、商品图、动作样片或声音**。用可见的缩略图、波形和引用标签说明各素材管什么。例子是只借 A 的人物、B 的运镜、C 的环境声。允许先定便宜的静帧或低清样片，再生成关键镜头。高质量重生成可能改变内容，保留原样片供核对。
- **手上有现成镜头**。允许选择区间、对象或参考帧，拖片尾续接或圈出需要重拍的位置。分清重做画面、只换声音和音画一起重做。能靠剪辑、补录或混音完成的改动，先提供更可控的做法。
- **手上有讲稿或真人示范**。选一句试听、改读音、停顿、重音、情绪和语速。可直接录一遍让模型参考节奏。中英混读、专名、数字单位和跨句语气是重点。局部生成允许多读相邻上下文，最终写入范围另算。配音变长时，给出调整语速、调整停顿、延画面等选择，不擅自移动后续镜头。
- **手上有声音或节拍**。在播放头或选区录一声、哼一段或放入节奏参考，支持声音先行。能在原画面和混音中循环试听多个版本，也能独听。替换配乐的一段或一条分轨时保留已选人声、对白和节拍锚点。
- **已有熟悉的应用**。优先比较直接用原厂 App、官方 CLI/MCP、插件、工作流端点、导入导出与轻量本地面板。没有开放写回接口时，给出人工导出、拖回、自动对位和确认合并路径。明示哪些效果会丢失，不假设能完整往返。不要先造另一个全能编辑器。

### 3. 人和 Agent 共用可核对的结果

把“提出需求、安排生成、收到结果、决定采用、交付”区分清楚。生成完成默认进入候选区，用户可以事先授权合格结果自动采用，但已锁内容不得被隐式覆盖。候选应可在相同时间点和相同混音下 A/B 回放、收藏、撤回、沿用设置，保留人工调整。人选 B 后说“接着做”，Agent 必须知道 B 是当前采用版。聊天历史清空、工程重开或换模型后仍可恢复。

区分明确锁定、仅作参考、允许探索和未知。用户说“喜欢 B 的节奏”不等于批准其中的人物、音乐或文案。记录每项决定的对象、范围和来源。对相邻镜头、字幕、口型或混音受影响的情况，展示影响范围，优先局部更新。若人已在原 App 里修过一版，旧生成任务晚到，只能作为候选，不能覆盖新决定。

用本次调研决定底层实现。接口至少能表达目标及源版本、素材角色、可改范围、禁止改动项、备选数量、成本上限、实际执行模型、任务标识、返回媒体及时间映射。区分模型能原生保证、可经剪辑合成保证、只能尽力和完全不支持的约束。不能用一句“请保持其他部分不变”冒充已锁定。保护区要通过工程差异和解码后的实际音视频复核，允许合理编码误差。

按模型、入口和账号查询能力。需要时保留厂商特有控制，禁止静默丢弃参数或换用收费更高、会改变声音或数据去向的模型。提交前给出费用估计、上限或未知状态。区分故意再抽一版与网络重试，超时先对账。无法确认是否已扣费时不自动重提。处理中可取消、重连、续查，保留已获授权的原始产物及必要来源信息。模型退役后仍能用已存素材剪辑。区分重新执行配方和精确重现同一素材。

### 4. 先做一条能推翻设计的实验

在原计划中合并一个约 15 秒的三镜头样例。优先使用自制无敏感内容的素材，分离对白、环境声和音乐。用本地确定性替身模拟三版候选和异步任务，明确标注模拟，不拿它证明生成质量。

1. 人直接从第二镜头选区提出“替换背景，保留产品、原声和时长”，比较候选并选 B，手调一次切点。全过程允许关闭 Agent。
2. Agent 接手，只改一句含数字和英文专名的旁白，沿用 B 和手调切点。保留音乐节拍、前后镜头和未选台词。让人带画面试听并撤回一次，再选择最终版本。
3. 同时模拟旧候选晚到、回执丢失、重复回调、模型缺少局部修改能力和用户在外部 App 里改版。分别验证无覆盖、无重复提交、明确降级、修改可追踪。对模型无法维持的画面约束，返回待复核或不可满足，不能伪报成功。
4. 关闭会话并重开工程，确认能继续修改。导出后独立回读音画，验证保护范围。清晰标明无法从普通 MP4 恢复的源图层或分轨。

先比较熟悉 App 的原生直操、纯对话、直操与 Agent 接力。任务、素材、可用候选与等待条件匹配，轮换顺序。分开记录首次上手和第二轮返修。测从提出要求到选定可用版本的主动操作时间、等待、来回描述次数、误改锁定内容、回滚成功、每个采用片段所耗生成次数与费用。真人愿意继续用哪种方式、在哪一步夺回控制，单列原话及原因。没有真人试用时只交可复测任务与客观数据。

首轮只实现最具判别力的一条轻量操作路径和一条可脚本调用路径。先拿现成 App 加简单交接文件作为强基线。若已足够，缩小 OVM 的职责。若跨工具接力确实显著减少返工，再扩大适配范围。

### 5. 约束和交付

按根目录 AGENTS.md 的新版分支安排执行，旧版只归档，不做对照。直接在 main 提交并推送经过验证的新版里程碑。保护本地工作，默认零额外付费。不使用 Astra 批量评测、自动裁判或冒充用户。不默认上传任何材料、消耗账号积分或使用他人声音肖像。离线可验证的工作继续做。

输出一份简短证据矩阵、三条实际工作流、入口与能力差异、优先集成和明确暂缓的理由、可运行接力样例与结果。重点回答一个问题：如果用户明天已经能在最喜欢的应用里生成满意素材，他为什么还愿意让 OVM 参与下一次修改？

## 二、2026-12-18 调研记录与反例

以下基于公开说明、论文和社区报告，没有用付费账户制作样片。它们用于决定要测什么，不能代替产品实测。每个链接都应在开发时核对对应的版本、地区和账号权限。

### 创作过程与直接竞品

| 环节 | 已有工作方式与证据 | 应优先验证什么 |
|---|---|---|
| 一句话发起或自己直接生成 | [12 月 15 日 Google Flow Agent 预览](https://blog.google/innovation-and-ai/models-and-research/google-labs/google-flow-agent-preview/)面向部分 Ultra 用户开放多镜头规划、旁白和配乐。[官方开关](https://support.google.com/flow/answer/17093911)允许退回标准提示框，[直接模式](https://support.google.com/flow/answer/16353334)可拖入首尾帧、选模型与数量。 | 一次简单生成能否像原厂输入框一样短，同时保留委托整段的选项？ |
| 剧本、角色和分镜 | [即梦工作室](https://jimeng.jianying.com/tutorials/drama-studio/product-manual)建议先做关键镜头。[短剧画布](https://jimeng.jianying.com/tutorials/drama-studio/canvas)可连接角色、场景和参考素材。[导演台](https://jimeng.jianying.com/tutorials/drama-studio/director)让人摆姿势、机位和运镜。[创作 CLI](https://jimeng.jianying.com/tutorials/drama-cli)已提供模型目录、估价、批量执行与回写。 | 用原厂 CLI 加网页精修做强基线。若 OVM 只把同一件事多包一层，停止该模块。 |
| 视觉探索 | [Luma](https://lumalabs.ai/learning-hub/the-new-luma-app-creative-multimodal-agent)将自然语言与画板直操放在同一空间。[Nano Banana 3](https://blog.google/innovation-and-ai/models-and-research/gemini-models/nano-banana-3/)提供图像对象选择与分层。[Runway Edit Studio](https://help.runwayml.com/hc/en-us/articles/51683104370451-Creating-with-Edit-Studio)允许先试改关键帧再扩到视频。 | 对构图、商品外观和光线要求很具体时，比较先选静帧与直接出视频的有效成本。 |
| 生成、延长、局部重拍 | [Seedance 2.5](https://console.volcengine.com/ark/region%3Acn-beijing/docs/seedance-2-5)区分参考、编辑、延长及条件限制。[Runway 侧说明](https://help.runwayml.com/hc/en-us/articles/53542207042323-Creating-with-Seedance-2-5)是另一个入口。[可灵 4.0](https://ir.kuaishou.com/news-releases/news-release-details/kling-ai-officially-launches-next-generation-kling-40-raising/)强调多参考和多关键帧。[Gemini Omni 1.2 Flash](https://blog.google/innovation-and-ai/technology/developers-tools/introducing-gemini-omni-1-2-flash/)支持多轮编辑。 | 同名模型不同入口的限制可能不同。把参考角色、时间范围、是否生成原声和是否包含原片逐项核对。 |
| 人物、口型和旁白 | [HeyGen](https://help.heygen.com/en/articles/11381771-how-to-write-scripts-in-the-ai-studio)按场景组织脚本。[ElevenCreative](https://elevenlabs.io/docs/help-center/product/studio/studio/can-i-regenerate-individual-words-in-studio)可选词重生成，建议尝试完整短语。[Voice Changer](https://elevenlabs.io/docs/eleven-creative/playground/voice-changer)能借用真人示范的节奏与语气。[阿里云百炼](https://help.aliyun.com/zh/model-studio/voice-cloning-and-voice-design)区分设计音色和经授权的声音复刻。 | 判断修改一个词、一句话、一段表演各自需要多少上下文。跨句一致性可参考[分段请求衔接](https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/request-stitching)，需要验证具体模型支持。 |
| 译配和混音 | [Eleven Dubbing v2.5](https://elevenlabs.io/blog/eleven-dubbing-v2-5)关注跨语言表演保留。[Studio](https://elevenlabs.io/docs/eleven-creative/products/studio)允许人手动编辑后交还 Agent。 | 配音比原句多半秒时，谁决定挪停顿、改文案、扩镜头？按对白、伴奏和环境声分别试听差异。 |
| 音乐 | [12 月 15 日 Lyria 4](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/)可接收哼唱和乐器参考并编辑分轨。[Suno 的候选轨](https://help.suno.com/en/articles/13670913)支持原位独听和无损选择。[段落替换](https://help.suno.com/en/articles/3271873)适合试不同版本。 | 不要强迫音乐创作者把节奏翻译成文字。对比哼唱、选小节和纯文字，将版本放回同一混音比较。 |
| 音效和现场声 | [Firefly 时间线测试功能](https://helpx.adobe.com/firefly/web/firefly-video-editor/generate-audio/generate-sound-effects.html)允许用嘴模拟声音的时机和力度。[Premiere 延长工具](https://helpx.adobe.com/premiere/desktop/edit-projects/edit-with-generative-ai/generative-extend-overview.html)对音乐、对白及色彩有具体限制。 | 将声音放到准确画面上，验证声音峰值位置、画面延长边界、对白是否变化。 |
| 本地或云端执行 | [LTX Desktop](https://github.com/Lightricks/LTX-Desktop/blob/main/docs/tools-and-options.md)支持音频驱动和局部重拍。[LTX-2 源码](https://github.com/Lightricks/LTX-2/blob/main/packages/ltx-pipelines/src/ltx_pipelines/retake.py)可分别控制音画重生成。[ComfyUI 本地服务](https://docs.comfy.org/development/comfyui-server/comms_routes)暴露队列、历史和执行接口。[fal](https://fal.ai/docs/documentation/model-apis/inference/webhooks)支持异步回调。 | 区分排队、已接收、结果已回收、已入工程和已采用。分开测本地排队与推理时间。 |
| 原厂 App、工作流和 Agent | [Runway 创作 MCP](https://help.runwayml.com/hc/en-us/articles/51931843164691-Connecting-to-Runway-MCP)会使用账号积分，重试也可能收费。[Runway Dev MCP](https://docs.dev.runwayml.com/guides/mcp/)服务开发接入。[Runway Workflows](https://docs.dev.runwayml.com/workflows/)可把画出的工作流发布为端点。 | 能接 MCP 并不代表有共享工程写权限。弄清哪端发起任务、从哪扣费、谁能取回资产、能否带回可编辑状态。 |
| 生命周期 | [OpenAI API 下线记录](https://developers.openai.com/api/docs/deprecations)已列出 Sora 2 系列，未列一对一替代。 | 先保住已采用的媒体、工程和生成参数。模型消失后仍可继续剪辑，不承诺相同随机种子能复原视频。 |

### 人因证据与用户反馈

- [VideoMaker 研究](https://arxiv.org/html/2611.12605v1)包含 12 位创作者访谈和 30 人被试内研究。创意从前期传递到后期有帮助，但已确认意图和 AI 自由发挥之间的边界很难持续维持。测试人工选定的属性在下一步是否仍然成立。
- [Doki](https://arxiv.org/html/2603.09072v1)的一周日记研究有 10 人、46 个视频。文本有助于草拟与组织故事，时间表达和精确控制有局限。[Vidmento](https://research.adobe.com/news/vidmento-filling-the-gaps-in-your-video-story-with-contextual-ai/)则研究如何从已有素材补足故事。两类入口都要覆盖。
- [音乐制作民族志](https://arxiv.org/html/2605.29931v1)讨论效率、控制和创作自主权的张力。观察专业用户在什么时候选择让工具停手。
- [Flow 用户讨论](https://www.reddit.com/r/GoogleFlow/comments/1ymg0g1/the_new_ui_is_so_bad/)中有人抱怨原本简单的多候选生成要多次点击，其他人指出可关闭 Agent。这里能提出的是默认路径与可发现性问题，不能据此声称所有用户都偏好旧界面。
- [视频重抽成本讨论](https://www.reddit.com/r/generativeAI/comments/1ymztzg/how_are_you_guys_not_going_broke_making_ai_videos/)提到先锁静帧、局部修复。[分镜测试者](https://www.reddit.com/r/aivideomaking/comments/1vps8pb/after_100_tests_these_are_the_things_that/)发现保持同一角色可能牺牲构图变化。[Suno 用户](https://www.reddit.com/r/SunoAI/comments/1w58sou/unable_to_replace_a_small_section/)报告局部替换超出原范围。[终剪工具讨论](https://www.reddit.com/r/aivideos/comments/1x0yxfl/what_are_you_using_for_the_final_edit_of_your_ai/)中创作者仍跨工具完成合成与交付。以上是不同个案，不提供总体偏好率。

### 立项判断

最值得验证的产品假说是，创作者可以留在偏爱的声音、画面或剪辑工具中做审美决策，OVM 让这些决定跨工具、跨模型、跨轮次延续，减少重新描述、误改、整段重做和重复收费。若同一厂商工具已经覆盖需求，并且没有跨工具返修成本，就直接使用现有入口。
