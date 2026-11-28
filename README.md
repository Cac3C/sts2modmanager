# 杀戮尖塔 2 模组管理器 (STS2 Mod Manager)

本项目不会长期更新。由于最近创意工坊更新，大部分模组无法在steam上看到名称和图标，故制作此管理器应急

一个简洁、轻量的《杀戮尖塔 2 (Slay the Spire 2)》原生 Windows 桌面模组管理器（Python + PyQt5），支持模组名称与缩略图预览、原生开关控制以及拖动调整模组加载顺序。

## 功能特性

- **开箱即用，自动定位路径**：
  - 首次启动自动读取 Windows 注册表与 Steam `libraryfolders.vdf`，自动定位 Steam 创意工坊目录（AppID `2868840`）、游戏本地 `mods` 目录、`%APPDATA%\SlayTheSpire2` 下的 `settings.save` 以及 Steam 订阅状态文件。
  - 若未能自动找到全部路径，首次启动将弹出路径引导窗口；随时也可点击右上角 **「路径设置」** 手动自定义模组文件夹或切换多 Steam 存档账号。
- **拖动排序即加载顺序**：
  - 列表顺序与游戏原生 `settings.save` 中 `mod_settings.mod_list` 的顺序保持一致。
  - 直接按住任意模组卡片上下拖动，即可调整模组加载顺序并实时写回 `settings.save`；右侧详情栏也提供 **置顶 / 上移 / 下移** 微调按钮。
  - 提供 **「按依赖自动排序」**（与游戏一致的拓扑排序算法），一键将前置库（如 `BaseLib`、`RitsuLib` 等）排到依赖它们的模组之前，同时保留其余模组的相对顺序。
- **原生安全开关控制**：
  - 支持单个模组开关、当前筛选列表批量全开/全关，以及顶部 **「游戏模组总开关 (`mods_enabled`)」**。
  - 直接安全读写游戏原生 `settings.save`（完整保留画质、音量、键位等所有其余设置，首次修改自动创建 `settings.save.sts2mgr.bak` 备份，原子写入避免文件损坏），不改动或搬移 Steam 工坊原始文件。
  - 同步读取 Steam 的 `2868840_subscriptions.vdf`，自动标注在 Steam 客户端中被「本地禁用」的模组。
- **缩略图与工坊标题**：
  - 后台异步批量拉取 Steam 创意工坊官方缩略图与标题并缓存至本地 `.cache/` 目录（二次打开秒开）。
  - 离线或本地模组会自动读取目录内 `mod_image.png` 或解析 Godot `.pck` 内嵌缩略图；无图片时自动生成统一风格的占位图标。
- **搜索、筛选与依赖检查**：
  - 支持按模组名、工坊标题、ID、作者实时搜索，并按「全部 / 已启用 / 已禁用 / Steam 可加载 / Steam 本地禁用 / 本地 mods」快速筛选。
  - 自动检测前置依赖是否缺失或未启用，支持一键启用已安装的缺失依赖。

## 快速开始

### 方式一：直接下载发布版（推荐）
在 [GitHub Releases](https://github.com/Cac3C/sts2modmanager/releases) 页面下载 `STS2ModManager.exe`，放在任意目录双击即可运行（配置 `config.json` 与缩略图缓存 `.cache/` 将保存在程序同级目录）。

> **关于首次运行提示「Windows 已保护你的电脑 / 未知发布者」的说明**  
> 本工具为个人开源免费项目，暂未购买商业代码签名证书，因此 Windows Defender SmartScreen 在首次运行时会弹出未知发布者提醒。点击弹窗中的 **「更多信息」→「仍要运行」** 即可正常打开。  
> 所有发布版 `STS2ModManager.exe` 均由本仓库 [GitHub Actions](https://github.com/Cac3C/sts2modmanager/actions) 直接从公开源码自动构建并附带 `.sha256` 校验文件；若仍有顾虑，也可直接阅读源码并使用下方「方式二：从源码运行」或自行打包。

### 方式二：从源码运行

需要 Python 3.10 及以上版本：

```bash
git clone https://github.com/Cac3C/sts2modmanager.git
cd sts2modmanager
pip install -r requirements.txt
python main.py
```

安装完依赖后，也可以直接双击 **`启动模组管理器.bat`** 无黑框启动。

## 打包单文件 EXE

如需自行编译可分发的单文件 Windows 程序（用于发布 GitHub Releases），直接双击 **`build_exe.bat`**，或在终端执行：

```bash
pip install pyinstaller
python -m PyInstaller --clean --noconfirm sts2_manager.spec
```

生成的可执行文件位于 `dist\STS2ModManager.exe`。

## 常见问题

**Q：为什么有的模组在管理器里显示「已启用」，但同时带有「Steam 本地已禁用」提示？**  
A：《杀戮尖塔 2》启动时先由 Steam 客户端传入已启用订阅的工坊模组，再根据 `settings.save` 决定开关与加载顺序。若某个工坊项在 Steam 客户端的「游戏属性 → 创意工坊」中被取消勾选（本地禁用），Steam 不会将其传给游戏，需先在 Steam 侧勾选后再由本工具管理。

**Q：修改开关或顺序后需要重启游戏吗？**  
A：是的，游戏仅在启动时读取 `settings.save` 中的模组列表与顺序；请先调整好后再启动游戏。

## 开源协议

本项目采用 [MIT License](LICENSE) 开源。
