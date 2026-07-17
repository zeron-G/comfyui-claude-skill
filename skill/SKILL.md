---
name: comfyui
description: 调用本地 ComfyUI 画图/生成视频（SDXL/Illustrious/WAN），从 Civitai（C站）搜索下载模型，管理本地 ComfyUI 服务器/节点/更新。Use when the user wants to generate images or videos, search or download models from Civitai, or manage the local ComfyUI install.
---

# 本地 ComfyUI 操作手册

> 安装后请按自己的机器修改本表和 `scripts/` 里两个脚本顶部的路径常量。

## 环境（按机器修改）

| 项 | 值 |
|---|---|
| ComfyUI 本体 | `D:\data\code\github\comfyui\ComfyUI`（git clone，stable release） |
| 运行环境 python | `D:\data\code\github\comfyui\ComfyUI\.venv\Scripts\python.exe`（含 requests） |
| comfy-cli | `D:\data\code\github\comfyui\.venv\Scripts\comfy.exe` |
| 服务器地址 | `http://127.0.0.1:8188` |
| 模型根目录 | `D:\data\code\github\comfyui\ComfyUI\models` |
| 输出目录 | `D:\data\code\github\comfyui\ComfyUI\output`（视频在 `output\video`） |
| 服务器日志 | `D:\data\code\github\comfyui\server.log` |

自定义节点策略：**保持内核纯净**。能用核心节点解决就不装自定义节点。Manager 以 pip 包（`comfyui_manager`）形式装在运行 venv 里。

## 服务器管理

任何生成操作前，先确认服务器在跑：

```
curl -s -m 3 http://127.0.0.1:8188/system_stats
```

没在跑就后台启动（PowerShell，启动后轮询 system_stats 直到就绪，冷启动约 10-20 秒）：

```powershell
Start-Process -WindowStyle Hidden `
  -FilePath "D:\data\code\github\comfyui\ComfyUI\.venv\Scripts\python.exe" `
  -ArgumentList "main.py","--listen","127.0.0.1","--port","8188" `
  -WorkingDirectory "D:\data\code\github\comfyui\ComfyUI" `
  -RedirectStandardOutput "D:\data\code\github\comfyui\server.log" `
  -RedirectStandardError "D:\data\code\github\comfyui\server.err.log"
```

停止：`Get-NetTCPConnection -LocalPort 8188 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`
中断当前生成：`curl -X POST http://127.0.0.1:8188/interrupt`；查队列：`GET /queue`。
释放显存但不关服务器：`POST /free`，body `{"unload_models": true, "free_memory": true}`。
出问题先看 `server.err.log` 尾部。

## 画图 / 生成视频

用 `scripts/run_workflow.py`（纯标准库，任何 python 均可运行）提交本 skill `workflows/` 目录下的 API 格式模板，`--set 节点ID.输入名=值` 覆盖参数，`--randomize-seed` 随机种子。脚本阻塞至完成并输出 JSON（含输出文件绝对路径）。

| 模板 | 用途 | 关键 --set 参数 |
|---|---|---|
| `sdxl_t2i.json` | SDXL/Illustrious 文生图 1024² | `2.text`(正向) `3.text`(负向) `1.ckpt_name` `4.width/height` `5.seed` |
| `wan21_t2v.json` | WAN2.1 文生视频 832×480×33帧 | `5.text`(正向) `7.width/height/length` `8.seed/steps` |
| `wan22_i2v.json` | WAN2.2 图生视频（lightx2v 4步加速）640²×81帧 | `11.image`(input目录内文件名) `8.text` `12.width/height/length` `13.noise_seed` |

示例：

```
python "%USERPROFILE%\.claude\skills\comfyui\scripts\run_workflow.py" ^
  "%USERPROFILE%\.claude\skills\comfyui\workflows\sdxl_t2i.json" ^
  --set "2.text=1girl, silver hair, cyberpunk city, masterpiece" --randomize-seed
```

要点：
- i2v 的输入图必须先放进 `ComfyUI\input\`，然后 `--set 11.image=文件名.png`。
- checkpoint 在子目录时用**反斜杠**（Windows 服务器按本地路径列出）：`sd\某模型.safetensors`；不确定就查 `GET /object_info/CheckpointLoaderSimple` 拿精确文件名。
- 视频长度 length 必须是 4n+1（33=2秒, 81=5秒 @16fps）。
- 只接受 API 格式 workflow（`{节点id: {class_type, inputs}}`）；UI 里用 Export (API) 导出。
- 用户自己保存的工作流在 `ComfyUI\user\default\workflows\`（UI 格式，不能直接提交）。
- 服务器实际可见的模型/节点清单查 `GET /object_info/<NodeClass>`（如 `CheckpointLoaderSimple`）。
- 模板里引用的模型文件名要换成自己 `models` 目录里实际存在的（用上面的 object_info 查）。
- 量化格式注意：bnb-NF4 等量化 checkpoint 内核不支持（需对应自定义节点）；优先用 fp8/fp16 标准权重。

## Civitai 搜索与下载

用 `scripts/civitai.py`，**必须用运行 venv 的 python**（需要 requests）：

```
<ComfyUI venv 的 python.exe> civitai.py search --query "cyberpunk style" --types LORA --limit 5
<ComfyUI venv 的 python.exe> civitai.py info --model-id 12345
<ComfyUI venv 的 python.exe> civitai.py download --version-id 67890
```

- 认证：环境变量 `CIVITAI_API_TOKEN`（civitai.com/user/account 免费生成）。没有 token 时搜索可用，下载大概率 401。
- 下载自动按模型类型落到正确目录（Checkpoint→checkpoints, LORA→loras, VAE→vae, Controlnet→controlnet, Upscaler→upscale_models, TextualInversion→embeddings），支持断点续传（.part 文件）。
- 网络不通时设置 `HTTPS_PROXY` 环境变量走代理。
- **新模型放入目录后无需重启服务器**（自动按 mtime 重新扫描；workflow 里直接引用新文件名即可）。
- 下载完成后输出里的 `trainedWords` 是触发词，写 prompt 时要用上。
- base-model 常用值：`SDXL 1.0`、`Illustrious`、`NoobAI`、`Pony`、`Flux.1 D`、`Wan Video 2.2 I2V-A14B`、`Wan Video 2.2 T2V-A14B`、`Wan Video`。
- 注意：`--base-model` 和 `--query` 同时用容易过滤成空结果 `[]`；返回空时先去掉 `--base-model` 重搜，再从结果里人工挑基础模型匹配的版本。

## 节点与更新

- 装自定义节点（先确认核心真的做不到）：`comfy.exe --workspace "<ComfyUI路径>" node install <节点名>`，装完须重启服务器。
- 更新 ComfyUI 本体：
  ```
  git -C "<ComfyUI路径>" pull
  uv pip install --python "<ComfyUI路径>\.venv\Scripts\python.exe" -r "<ComfyUI路径>\requirements.txt"
  ```
- torch 升级注意：必须 torch/torchvision/torchaudio 三件套同源同版本升级（如 `--index-url https://download.pytorch.org/whl/cu130`），版本错配会导致启动时 access violation。
