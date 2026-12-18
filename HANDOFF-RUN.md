# H1 / H2 执行协议

承接 [NEXT.md](NEXT.md)。两道合成题，种子 42、43、44。每个种子先 H1 再 H2，各自以 Python 3.12 的 random.Random(str(seed)+题号) 洗牌下列七个条件。先锁定[工具、可见文件、版本和摘要](handoff-lock.json)，再生成顺序。共 42 个独立目录与会话。沿用 QWEN4.md 的单槽、校准、采样、Thinking high、上下文与输出预算。每轮种子递增，最多十轮、三次提交。每轮限一个 Python 脚本块，工具输出最多反馈 4096 字，不能截掉旧历史。格式或执行失败继续消耗轮数，生成截断即停。服务缺测保留部分报告，不能替换失败。

|条件|可见变化|配对|
|---|---|---|
|plain|可编程的普通文件和脚本，基版核对，另存新文件|主对照|
|optional|另有 version.txt 和 ovm，提示不点名|对 plain|
|index|仅在最初提示给出入口索引|对 optional|
|feedback|仅在 check 后给明确判定及下一步|对 optional|
|readback|仅在 check 后追加实际解码帧数、样本数、连续源帧起点和成片字幕|对 optional|
|late_plain / late_optional|开场读出 v1，首轮结束、提交生效前加入 v2，通知重读|两者互比，另各与自己的稳定版比|

模型可编写任意计算逻辑。隔离 CPython 读取指定副本，脚本通过 save 保留笔记，媒体工具有独立内存文件系统。导出统一提交整数区间，只接受两段，最终交付仍由可信的固定脚本重建。未开放宿主任意命令和任意文件写入。每轮最多三次沙箱媒体分析，不发布预览。预览文件上限 2 MiB。默认检查回执沿用上轮空列表或失败项，绝不返回目标时刻。判分器、答案、运行日志和其他题目不对脚本开放。

- 每次真实导出从最新人工版派生，另存候选。相同路径和决定复用已有结果。旧基版被拒，不替换当前候选。按最终选择重新从磁盘判分，主指标为终态硬条件全过且人工决定受保护。另计检查了最终候选且明确完成。错误覆盖单独否决。文件和工具读事件只作发现线索，不能推断理解或偏好。
- 计错误完成声明 / 全部完成声明，分母零留空。分开记录拒绝、无声明、返工、重复提交、基版冲突、媒体检查。分子包含失败与重试的时间及输入输出 token，冷启动另列。逐题逐种子给原始记录，配对统计胜平负。不能把同一题的多个种子视为独立创作者。
- 每轮 WASI 内存限 256 MiB，120 亿 fuel，外层脚本限时 40 秒。无宿主 shell、凭证、可写挂载或网络授权。媒体仅在独立的 WebAssembly 内存文件系统处理自由参数。测试断网、只读、越界路径拒绝、耗尽、基版保护、重放和错误完成后才允许计分。若不能满足则标记缺测。

## 本地复现

沿用 [Windows 环境](README.md) 和 [Qwen4 权重及运行器](QWEN4-RESULTS.md#运行边界与复现)，另需 Node 24。下列第一条命令仅用于准备工具，访问公共发行站并校验压缩包，未安装模型。后续命令可离线运行。每次使用全新的输出目录。两个路径变量分别指向已核实的本机 llama-server 和 GGUF。

~~~powershell
./setup-handoff.ps1
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py handoff_cases.py "runs/round3 fixtures"
if ($LASTEXITCODE) { throw 'Control failure' }
& $py verify_handoff.py "runs/round3 fixtures"
if ($LASTEXITCODE) { throw 'Isolation or replay failure' }
& $py handoff_eval.py "runs/round3 fixtures" --server $localServerPath --gguf $qwen4Gguf --out "runs/handoff q4"
~~~

原批次在运行前用 `--freeze` 新建锁文件。复现直接核对仓库中的锁，不重写。若版本或素材变化，保留旧锁，在独立副本中将其另存，使用 `& $py handoff_eval.py "runs/round3 fixtures" --freeze` 生成新锁后单列实验。实测、先决条件和数据均以非优化 Python 模式为准。

### 隔离范围

- 采用 [CPython 3.15.3 WASI](https://github.com/brettcannon/cpython-wasi-build/releases/tag/v3.15.3) 和 [Wasmtime 51](https://pypi.org/project/wasmtime/51.0.0/)。按 [WASI 文件能力](https://docs.wasmtime.dev/security.html)只读挂载标准库和每轮新建的副本。模型代码通过标准输入传给固定的宿主启动器，仅在 Wasm 实例内解释。各轮不继承进程状态，回传笔记和检查结果由宿主写入固定文件。
- 脚本自行指定的媒体参数只进 [ffmpeg.wasm](https://ffmpegwasm.netlify.app/docs/overview/) 单线程内存文件系统，镜像自带 FFmpeg 5.1.4，禁用联网接口。ffprobe 包装层有时丢弃底层退出码，启动器在返回 -1 时取实际入口函数返回值，预检同时验证正确源与缺失文件。可信的最终渲染和独立判分使用原生 FFmpeg 8.1。只允许经过类型、版本和范围检查的两段整数区间进入宿主导出脚本。脚本生成的媒体不传给宿主解码器。
- 没有将生成代码作为宿主命令运行。隔离预检不是对底层运行时所有实现的安全证明。只使用受控合成素材。目录、帮助、读文件和调用事件说明脚本做了哪些尝试，不能证明模型理解文件，也不能认证听感。
