# comfyui-claude-skill

A Claude Code skill that turns a bare-metal **ComfyUI core install** into a fully AI-driven image & video pipeline — no launcher, no dashboard, no browser. Ask Claude to draw something and it queues the workflow over ComfyUI's HTTP API; ask for a model and it searches/downloads from Civitai into the right folder.

一个 Claude Code skill：只用 **ComfyUI 内核**（不要整合包、不要启动器），让 AI 接管画图/视频生成的全流程——生成走 HTTP API，找模型直接搜 C 站并自动落到正确目录。

## 功能

- **画图 / 生成视频**：`scripts/run_workflow.py` 提交 API 格式工作流，阻塞至完成并返回输出文件路径。内置三个实测模板：SDXL 文生图、WAN2.1 文生视频、WAN2.2 图生视频（lightx2v 4 步加速）。
- **Civitai 集成**：`scripts/civitai.py` 搜索/详情/下载，按模型类型自动映射目录（LORA→loras 等），断点续传，token 走 `CIVITAI_API_TOKEN` 环境变量。
- **服务器管理**：SKILL.md 内置启动/停止/中断/释放显存的标准操作。
- **内核纯净原则**：不预装任何自定义节点（Manager 以 pip 包形式存在，仅作为安装工具）。

## 从零搭建 ComfyUI（Windows + NVIDIA）

```powershell
# 1. 独立环境 + comfy-cli（需要 https://github.com/astral-sh/uv）
uv venv .venv --python 3.12
uv pip install pip comfy-cli --python .venv\Scripts\python.exe

# 2. 安装 ComfyUI 内核（会在 ComfyUI\.venv 创建运行环境）
.venv\Scripts\comfy.exe --skip-prompt --workspace ".\ComfyUI" install --nvidia --cuda-version 12.9 --version latest --fast-deps
.venv\Scripts\comfy.exe --skip-prompt set-default ".\ComfyUI"
```

**已知坑：torch 三件套版本错配。** comfy-cli 可能装出 torch 2.9 + torchvision 0.23（不匹配），启动时报 `Windows fatal exception: access violation`。修复：

```powershell
uv pip install --python ".\ComfyUI\.venv\Scripts\python.exe" --index-url https://download.pytorch.org/whl/cu130 --upgrade torch torchvision torchaudio
```

（RTX 50 系 Blackwell 需要 cu128+；cu130 可启用 comfy_kitchen 的 fp8 优化。）

**已有模型库？** 两种方式：同盘直接把 `models` 目录合并移动过来（瞬时）；或不动旧目录，配 `ComfyUI\extra_model_paths.yaml` 指向它。

## 安装 skill

```powershell
.\install.ps1
```

（即复制 `skill\` 到 `%USERPROFILE%\.claude\skills\comfyui`。）装完后**打开 SKILL.md 把"环境"表和 `scripts/` 两个脚本顶部的路径常量改成你的实际路径**，并把模板里的 checkpoint 文件名换成你 `models\checkpoints` 里实际存在的。

## 使用

在 Claude Code 里直接说：

> 用 comfyui 画一张赛博朋克风格的城市夜景

> 把这张图做成 5 秒的视频

> 去 C 站找一个 Illustrious 的细节增强 LoRA 装上

实测参考（RTX 5090）：SDXL 1024² 约 6-8 秒；WAN2.2 i2v（4 步加速）832×480×81 帧约 40 秒。

## 仓库结构

```
skill/            # Claude Code skill 本体（SKILL.md + 脚本 + 工作流模板）
install.ps1       # 复制 skill 到 %USERPROFILE%\.claude\skills\comfyui
.gitignore        # ComfyUI 安装目录/模型/生成产物/venv/日志 全部排除
```

> 本仓库只包含 skill 代码。ComfyUI 本体、模型权重、生成的图片视频均不在版本控制内。
