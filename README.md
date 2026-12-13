# FirstMelody · Dalamud Plugins

在 Dalamud 中添加一次仓库，即可安装和更新 LithiumXIV 与 SodiumXIV。

## 仓库地址

```text
https://raw.githubusercontent.com/FirstMelody/DalamudPlugins/main/pluginmaster.json
```

在游戏中输入 `/xlsettings`，进入「实验性功能」→「自定义插件仓库」。粘贴上面的地址，添加并启用，保存设置。输入 `/xlplugins`，搜索插件名安装。

已订阅 LithiumXIV 旧源的用户可以继续使用原地址。迁移时请替换旧条目，避免重复订阅。

## 插件

| 插件 | 功能 | 游戏内命令 |
| --- | --- | --- |
| <img src="https://raw.githubusercontent.com/FirstMelody/LithiumXIV/main/assets/icon.png" width="32" alt=""> [LithiumXIV](https://github.com/FirstMelody/LithiumXIV) | 主线程与渲染优化，支持国服和国际服 | `/fopt status` |
| <img src="https://raw.githubusercontent.com/FirstMelody/SodiumXIV/main/assets/icon.png" width="32" alt=""> [SodiumXIV](https://github.com/FirstMelody/SodiumXIV) | DLSS、XeSS 超分，FSR FG、XeFG 补帧与无边框 Flip | `/sodium` |

补帧仍在测试中。使用前请阅读对应插件的兼容性说明。问题反馈请附上插件版本、游戏版本及复现步骤。

## 索引更新

[新源](https://github.com/FirstMelody/DalamudPlugins/actions/workflows/sync.yml) 和[兼容旧源](https://github.com/FirstMelody/LithiumXIV/actions/workflows/sync-feed.yml) 每半小时分别检查一次已上架的版本，也可手动触发。GitHub 的任务调度与缓存可能让两个地址短暂显示不同版本。安装包由各插件自己的 GitHub Releases 提供。

两个源都直接读取 [LithiumXIV](https://github.com/FirstMelody/LithiumXIV/blob/main/repo.json) 和 [SodiumXIV](https://github.com/FirstMelody/SodiumXIV/blob/main/repo.json) 各自的发布记录。同步时核对版本、下载地址和发布资产。索引有变更时，下载对应安装包，校验 SHA-256 及包内清单。校验失败时保留上次通过的索引。
