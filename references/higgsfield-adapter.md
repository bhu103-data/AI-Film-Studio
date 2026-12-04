# Higgsfield engine adapter

> V9.2 funding gate: `references/ultra-free.md` is mandatory. All default generation must use only the current Higgsfield 3-day unlimited trial (`use_unlim=true`); no limited free counters, ordinary credits, alternative engines or paid fallback. Any other funding source requires explicit bounded authorization for the current request only. If unavailable or uncertain, block generation and preserve assets. Quality requirements do not imply spending consent. Free local non-generation postproduction and planning may continue.
官方文档：https://higgsfield.ai/blog/cinema-studio-4-0-complete-guide (2026-10-27)；https://higgsfield.ai/creator-hub/help-center/tools/how-do-i-use-cinema-studio；https://higgsfield.ai/creator-hub/help-center/tools/which-higgsfield-tool-should-i-use
官方说明：Cinema Studio 4.0 提供题材、年代、节奏、摄影机/镜头风格、光圈、运镜、灯光、色板、表演和参考资产控制，以及原生声音；网页指南称单次最长30秒、最高1080p，API能力可能不同。参数随模型、版本和渠道变化，不硬编码接口名、价格或分辨率。Supercomputer 可用时可协调计划；Canvas 可用时串联工作流，不能假设当前连接器支持所有网页功能。

## Runbook
1. 读取实际宿主工具定义，发现 Higgsfield models_list/search/get；检查真实参数、角色参考支持、首尾帧、音频、输出时长与分辨率。若无模型入口，输出可粘贴的英文 prompt 和 UI 参数；不伪造工具调用。
2. 资产锁：角色身份/服装、环境、道具、声音各自参考角色和范围。仅授权素材；图像参考负责身份，不隐式复制姿势和背景。实际引用 ID 来自已确认上传或成功生成；不得把本地占位符当远程ID。已通过参考不重复生成。先做 hero frame 和高风险运动/对白测试，模型支持时用 I2V；连续镜头可用首尾帧或视频参考。文本生成用于不依赖身份的简单建立镜头。短镜头为默认2–6秒剪辑长度，不等于模型支持的原生时长；必要时生成更长再裁剪。
3. 报价：读取 workspace/balance 与 entitlement；可用 estimate_video_cost（及图像/音频对应报价）核对实际输入。某些报价含上传副作用，先确认上传授权，复用已上传ID；使用报价返回的精确请求引用或规范参数。报价不等于输入验证，检查 input_check、coercion、参考角色和实际时长。未经明确授权不得使用积分；默认 cap=0，允许免费路线也需确认余额、真实免费适用条件且不启用订阅/试用/自动充值。用户可一次授权项目总积分上限；先扣除已花与待处理最大可能成本，保留可调默认20%修复预算。额度不足输出计划与成本缺口。禁止拆分绕过批准。
4. 生成：根据宿主工具约束调用 generate_video / generate_video_batch（若可用，独立镜头组内可并行，依赖先后顺序不能并行）。提交前保存请求指纹与 shot_id；返回 job_id 后写入状态，失败/不确定先查状态，不能盲目重复提交。不得把 queued/processing 称作成片；只报告实际返回。检查每个完成的媒体，评估声音与画面；不擅自购买分析额度。对未检查素材标记 review_pending。
5. 失败分类：身份→重用确认参考和重新构图；空间→核对平面图和前后状态；动作→缩短/拆镜、改动作；对白/口型→允许的对白补录和口型工具；音乐串入→优先独立对白/音效替换或无音重生（经授权）；字幕→后期重建；光色→局部调色。每镜头默认最多2次针对性修复，均纳入总预算；超过则标记 blocked 或采用已批准替代镜头。
6. 后期：使用可用编辑/合成工具做 picture lock 后音频、字幕；支持时输出可播放视频、独立字幕；否则交付精确剪辑清单与待执行任务，不冒称已剪辑。

## Prompt contract (English)
SCENE CONTEXT / STORY PURPOSE; ACTIVE REFERENCES (exact ID, scope: identity/outfit/location/prop/voice; not pose unless needed); TIME & LOCATION; SHOT SIZE / CAMERA POSITION / MOTIVATED MOVE; ONE CORE ACTION with start and end state; PERFORMANCE & EYELINE; LIGHT / PALETTE / PHYSICS; CONTINUITY with adjacent shot; AUDIO (exact speaker line, natural ambience, synced Foley; NO MUSIC, NO NARRATION unless allowed); POSITIVE LOCKS (identity and assets); NO overlay text, logos/watermark, unintended music, deformities. UI controls only when supported; never duplicate contradictory instructions. Multi-shot sequence only if tool supports controlled timeline and can isolate failure; timestamp each shot with one core action.

## Contest mode
Only when user specifically requests submission. Recheck current official rules before generating assets; use designated contest project, record creation window, model/asset provenance, audio rights, permitted external editing. Do not change privacy or submit/publish without explicit permission. Contest rules vary; prior winners do not imply eligibility in later contests. Normal films do not require contest project or public prompts.

## V9.3 最大免费有效生成时长（与最大队列同时执行）
在用户未另指定生成片段时长时，默认请求当前任务所选 Higgsfield 模型、模式、分辨率及三天无限权益实际允许的最长有效生成时长；不得仅因旧默认5秒或4–8秒而缩短。每次先查实时模型限制和免费适用条件，不能把标称上限当免费承诺。当前能力快照：Seedance 2.5 允许4–30秒整数，优先争取30秒；Seedance 2.0 允许4–15秒整数（仍遵守仅在明确需要原生4K等工具路由条件下选用），优先争取15秒。若最长配置不免费或不可用，按已证实的免费组合选择次长有效时长，禁止积分回退。原生时长与成片剪辑时长分别记录。长片按可控连续段落规划，优先在单次长生成中利用明确时间段的连续表演或模型支持的多镜头叙事，先锁定人物、服装、空间、声音和前后帧；用户已确认的总时长、镜头节拍及剧情顺序优先，不把30秒素材强行拉长、重复或塞入成片。短片、指定时长、短风险试拍、快速动作、口型、人物接触等只有在用户要求、连续性或画质风险确有需要时可用更短免费时长，说明原因；合格长片段可精剪，必要时仅修复局部。实际生成时长和队列容量同时最大化：每个独立合格任务使用最长有效免费时长，按实际允许空位并行，空位释放后补充下一批，禁止为填时长或队列制造无用素材。无免费权益即停止生成，任何特殊收费额度仍须当前任务明确授权。此节覆盖旧文档中的默认4–8秒生成、无需填充最大时长等冲突表述；成片默认时长及质量标准不变。
