# AI-Film-Studio V10.0 — unified cinematic production and personal studio

完整电影制作与全领域项目总控。默认真实实拍电影风格，保留角色、服装、道具、产品、环境、声音与镜头资产管理；支持导演、剧本、摄影、声音、后期、交接与验收。用户明确的类型、风格及项目协议优先。

## 入口
- [电影制作 Skill](SKILL.md)：电影、广告、科幻、宣传片等13类专项，Seedance 意图优先导演、提示词编译与续拍。
- [AI Personal Studio V2.1 总控](personal-studio/SKILL.md)：电影、网页、游戏、像素艺术、软件、简历、课程、数据、行政等任务路由；[路由表](personal-studio/registry.json)、[专项验收](personal-studio/quality-gates.md)、[交接本](personal-studio/handoff.md)。
- [资产库](references/asset-library.md)、[资产清单](templates/assets.json)、[计划书](templates/计划书.md)、[进度](templates/进度.md)。
- references/：专项导演、Higgsfield、严格无限免费、叙事对白、声画字幕、流程与来源审查。
- templates/：项目、镜头、评分、执行账本与资产模板。examples/：计划示例。scripts/：计划结构校验器。

## 使用
在支持技能与连接工具的宿主读取相应入口及引用文件，再给出项目目标。示例：按总控继续电影制作，核实交接本并执行下一项。默认仅允许实时核实的 Higgsfield 三天无限免费权益，严格禁止收费回退；最大合规队列与最长有效免费时长均以实时能力及实际项目需求为准。宿主需具备相应工具和授权；本仓库不自动安装工具、不含视频引擎，不保证获奖或免费资格。

## 校验与隐私
运行 `python scripts/validate_plan.py examples/gravity-project.json examples/gravity-shots.json` 检查示例结构。实际视听、字幕、质量评分和运行验收需实际媒体及证据；不得以模板校验替代。此处资产清单为模板，不是实际生成媒体。项目私密素材、身份信息、账户状态和回执保存于授权私有工作空间，不提交公开仓库。来源与限制见 references/source-audit.md。公开可读不自动授权第三方素材再分发。
