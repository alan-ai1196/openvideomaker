# 第二轮 · 本地 Qwen4 Thinking

2026-12-18。项目所有者要求用已经下载的 Qwen4 继续，停用 Inkling 2。先复测首轮模型实验，再验证 Agent 是否会主动查找所需信息。首轮的 [预注册](EVAL.md)、[结果](RESULTS.md) 和 evidence.json 是历史记录，不覆盖，不把更换模型与改动运行环境合并归因为模型升级。

## 本地 Astra 收到后执行

1. 保留本机未提交改动，整合 main。检查用户本地模型目录、已配置的离线运行器、模型卡、权重元数据、量化、模板、设备空闲和可用内存。优先用用户下载的完整 Qwen4。不得回退到 Inkling、调用云端、付费推理或用 Astra 作答和打分。保留已有权重。不要把文件名当身份证明。多个候选时记录实际选择及原因。
2. 对照[对应模型卡](https://huggingface.co/Qwen/Qwen4-35B-A3B#best-practices)、[推理说明](https://huggingface.co/blog/qwen4)、[运行器文档](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)和本机版本帮助。该模型卡是配置起点，未预设用户下载的是哪一款。现有入口适用兼容 llama-server 的 GGUF。若本地为其他格式、模板或命令不兼容，先适配已安装的离线后端并补等价预检，不要重新下载模型、伪造别名或用不同格式的权重代跑。遇到阻塞也要提交已验证的部分及具体原因。
3. 固定本次代码版本、实际后端版本、权重与模板摘要、参数、运行次序、机器型号、素材摘要和排除标准。按下列命令执行，检查输出及备份。完成后把实际测量、失败分母、局限和下一步写入 QWEN4-RESULTS.md，附脱敏的逐组数据和可复现命令，直接快进推送 main。不要提交权重、令牌、原始思考、私人路径、用户媒体或大型输出。

## 运行

从 README 的 Windows 环境开始。先在工作区找到已有的 A/B 自制源，比对 evidence.json 中的 source。缺失才在新目录用 fixture.py 生成。素材哈希不同则记录原因并单列。以下变量指向本地可执行文件和 GGUF 首个分片，输出目录必须全新。

~~~powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m unittest -v test_probe
# 每一步确认成功后再继续。仅在对应原始素材缺失时运行以下两条制样命令。
& $py fixture.py "runs/speech A/original media" A
& $py fixture.py "runs/speech B/original media" B

& $py probe.py $localServerPath $qwen4Gguf "runs/speech A/original media" "runs/q4-menu-A"
& $py probe.py $localServerPath $qwen4Gguf "runs/speech A/original media" "runs/q4-locate-A" --locate A --seeds 42 43 44
& $py probe.py $localServerPath $qwen4Gguf "runs/speech B/original media" "runs/q4-locate-B" --locate B --seeds 42 43 44
~~~

- 仅本机回环、临时密钥、离线、单槽。正式运行前确认模型身份，校验有效上下文和输出上限。Thinking 保持开启，默认 high。temperature 1、top_p 0.95、top_k 20、min_p 0、presence_penalty 0、repeat_penalty 1。预检可用两个非计分校准题验证独立思考信号及最终 JSON 的分离。只看协议，不用校准题筛选模型能力。两次均无法验证就查模板与解析器，禁止关闭 Thinking 绕过。
- 单次生成上限 **65,536 tokens**，思考与最终答案合计。上下文默认 131,072，单独配置。设备吃紧先按本地版本调整卸载策略和缓存，必要时预先固定相同的 --ctx，最低 73,728。每次按实际渲染的对话检查剩余容量。不截断历史来凑额度。保留思考仅限同一试次内存，反馈只处理最终 JSON。服务加载限时 600 秒，单次请求超时 21,600 秒。报告冷启动和校准开销，超时、上下文耗尽、格式错误与长度截断分栏。排错后单独重跑，保留失败记录。
- 新目录和独立消息历史隔离每次尝试。每次导出都从 v1 重建。拒绝任意命令执行。独立检查器从磁盘读取工程、字幕与解码的实际音画。probe.json 每组更新，complete 为 false 的部分报告不得冒充完整实验。复核失败样例和成功样例，检查评分器，遵循[独立终态验收与重复试验原则](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)。

## 运行前固定的解释边界

- **复测**。源 A 沿用原任务、三种入口 × 三档指导、每组最多三轮，默认种子 42，每轮加轮号。初始九组按原顺序。保留原始产物通过率，同时单列显式要求 OVM 却用了普通脚本的情况。采样、解析、上下文、Thinking 和超时均有变化，禁止用两轮之差宣称模型能力提升。新协议拒绝多余参数，截断即停，不执行残缺动作。
- **探索**。A/B 各三个种子，各自配对“普通脚本”和“普通脚本加可选 OVM”，按种子打乱臂序。每次最多五轮，两边同样能查源字幕和 v1。要求恢复吞字并保留指定前导，初始任务不提供答案时间。只测从文本线索定位、操作和纠错。A/B 共享目标时间，不能当作两个独立的剪辑难题。不要把菜单选择解释成自由编程、原生工具调用、视听理解或真人偏好。
- **报告**。逐任务、逐种子列原始结果。区分尝试、服务缺测、合法动作、首选工具、真实产物通过、遵守委托、主动检查、完成声明及误报。无完成声明时误报率记空值。报告配对胜平负、总 token、墙钟时间、返工次数和每件合格交付的总成本，含失败。缺测和截断保留在尝试分母中另行解释。实际调用数、主动使用率及模型自述不作唯一成功标准。
- **下一步**。先冻结未给切点、答案位置不同的独立新题和判分，再测自然语言委托、人工先改后交接和错误版本保护。使普通工具与 OVM 组拥有同等素材和预算，允许两边使用同一隔离环境中的通用编程能力。独立测工具发现、执行反馈、读回证据的作用。安全隔离或视听能力不足则明确标缺测。现有九组不能推翻首轮的平台停止线，也不能否定真实 Agent 的增量价值。
