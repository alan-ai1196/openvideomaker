# <img src="assets/brand/OVM-Flow-Smooth-v2.svg" width="320" alt="OpenVideoMaker">

[人工改版交接结果](HANDOFF-RESULTS.md) · [42 次逐轮数据](handoff-evidence.json) · [隔离运行与复现](HANDOFF-RUN.md) · [Qwen4 菜单复测](QWEN4-RESULTS.md) · [首轮结果](RESULTS.md)

本机 Qwen4 Thinking 在两道人工改版合成题中使用隔离 Python 和媒体工具，42 次预定尝试中交付 40 份合格成片和工程，36 次检查并确认，1 次脚本失败未交付，1 次解析缺测。全部提交都走普通文件路径。继续暂停扩建平台，保留基版保护、重复请求复用和独立验收。[题目与判分](NEXT.md)。

本地实验，检验两件事。剪掉口播开头后，能否只恢复一个字并交回可改工程？人选定背景、手调切点后，脚本能否只替换一句旁白？

[结果与停止决定](RESULTS.md) · [研究证据](RESEARCH.md) · [研发计划](PLAN.md) · [预注册评测](EVAL.md) · [交接约束](docs/reboot/GENERATION.md)

首轮使用自制素材、Windows 系统语音和预制候选。没有在线模型服务，未获得真人偏好数据。成片、工程、截图和日志均在本地生成。面板只支持这个演示，生成按钮返回确定性样例。实验代码只处理自己生成的可信目录，请保留原始媒体和分轨。

## 本机复现

Windows、PowerShell 7、Python 3.12、Windows Microsoft Huihui Desktop 简体中文语音、微软雅黑和 Arial Bold、系统 PATH 上带 libx264、drawtext 与 AAC 的 FFmpeg/ffprobe 8.1。浏览器自动化使用已安装的 Chrome，不需要登录。以下命令从仓库根运行。每次使用新目录，避免覆盖先前证据。只在准备工具时联网。

~~~powershell
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe --only-binary :all: -r requirements.txt
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py relay_test.py "runs/handoff"
& $py handoff_check.py "runs/handoff/project files"
~~~

在 runs/handoff 下查看 panel-1440.png、panel-390.png、relay.json、handoff-1.json、handoff-2.json。工程在 project files，交付物在 B-130-revised 下的 review.mp4 和 master.mkv，前者适合观看。MP4 不能恢复产品遮罩、源镜头、候选、决定记录或分轨。保留整个工程目录。

### 亲手试一遍

~~~powershell
& $py handoff.py "runs/my project" init
& $py handoff.py "runs/my project" serve
~~~

打开输出的本机地址。选第二镜头的背景 B，采用，拖动背景切入到 130 帧。可以直接点试听新台词，来回比较混音、独听、采用和撤回。重新采用后再导出。刷新会重新读脚本或其他窗口保存的版本。按 Ctrl+C 停止服务。关闭后用同一目录再次 serve 就能继续，不再 init。

要让脚本接手，完成 B 和切点两次修改后先不要点试听，在同目录的另一 PowerShell 窗口执行以下命令。若状态不再是 v2，先核对实际修改。此处两个动作分别模拟创建任务和异步返回。脚本没有直接改动采用版的权限控制职责，actor 只用于记录来源，本机演示没有登录或权限隔离。

~~~powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
$p = "runs/my project"
& $py handoff.py $p status
& $py handoff.py $p act '{"id":"words","op":"request","actor":"script","base":2,"job":"words","target":"line-2","scope":"speech","line":"Nova Mini，续航十八小时。","model":"offline-fixture-v1","cap_usd":0}'
& $py handoff.py $p act '{"id":"returned","op":"receive","actor":"fixture","base":2,"job":"words","take":"revised"}'
~~~

点刷新再试听。相同请求 ID 和内容可重放，回调以任务和候选去重。费用不明先查状态，不能把重试当新生成。语句与参数只支持这组替身。脚本的角色标签不提供鉴权。普通文件流程可直接运行以下命令，输入表只含 bg、cut、voice。

~~~powershell
& $py sample.py "runs/handoff/project files" "runs/handoff/handoff-2.json" "runs/sheet export"
& $py handoff_check.py "runs/handoff/project files" "runs/sheet export"
~~~

### 口播和现成工具对照

只跑自编程及版本脚本没有第三方 Python 依赖。若不对照 MakeMyClip，直接跳过 Node 安装和 --native 参数，缺测不记零。完整对照需要 Node 24 和 npm。禁用安装脚本，运行时显式使用系统 FFmpeg。

~~~powershell
New-Item -ItemType Directory -Force .research/cli | Out-Null
'{"private":true}' | Set-Content .research/cli/package.json
npm install --prefix .research/cli --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org @makemyclip/editor@0.7.7
$clip = (Resolve-Path .research/cli/node_modules/@makemyclip/editor/dist/cli.js).Path
& $py run.py "runs/speech A" --group A --native $clip
& $py run.py "runs/speech B" --group B --native $clip
& $py native_handoff.py "runs/handoff" $clip "runs/native handoff"
~~~

每次有独立 report.json、试次目录（P1/V1/M1 等）、control 错例和中断目录。对照程序只收自制输入。下面分别重验、回看先前版本和直接渲染一个新窗口。窗口是成片时间，工程中的 keep 是源时间，均为毫秒半开区间。只处理本实验 8 秒、零起点、48 kHz 和 40 ms 栅格的媒体。检查器故意只认这两个委托。

~~~powershell
& $py check.py "runs/speech A/V1" V "runs/speech A/original media" A
& $py cut.py "runs/speech A/P1/final.json" "runs/review.mp4" --window 1600 2800
Push-Location "runs/speech A/V1"
& $py ../../../revision.py status
& $py ../../../revision.py render 1 --window 1600 2800
& $py ../../../revision.py render 2
Pop-Location
~~~

本地模型评测已切换到 Qwen4 Thinking。原九组复测与新任务分开记录。见[权重核对与评测约定](QWEN4.md)和[计时命令与独立复核](QWEN4-RESULTS.md#本地命令)。旧模型结果仅供追溯。

[许可证](LICENSE) · [外部工具说明](THIRD_PARTY_NOTICES.md)
