# v3.0 · DSH 观察记录与六段式编译

把预检清单、角色参考、服装参考及每片最多两张接触表交给 DSH。以渲染方向为坐标系，观察每个窗口的动作、视线、表情变化和镜头移动。输出一个 JSON 对象。`scene_summary_zh` 用中文，其余描述用简短英文。相同角色共用 `character_profile`。禁止用上一窗的神态补写未观察到的细节。

## 可编译的单窗示例

```json
{
  "character_profile": {
    "face": "Oval face, straight brows and a slender nose",
    "hair_headwear": "Black hair tucked beneath a blue cap",
    "outfit_visual": "Blue cotton jacket with a canvas belt and folded cuffs",
    "outfit_core": ["canvas belt", "folded blue cuffs"],
    "skin": "natural matte skin in daylight",
    "closed_eye_note": "The brow follows the timing of the blink",
    "no_skirt_words": true
  },
  "clips": [{
    "cid": "A01",
    "scene_summary_zh": "人物在长椅边转身",
    "rotate_mode": "cw90",
    "segments": {
      "s1": {
        "outfit_mode": "prompt_065mp",
        "wide_shot": true,
        "zero_face": false,
        "has_male_face": false,
        "allow_push_in": false,
        "windows": [{
          "posture_framing": "The subject shifts weight to the left beside the bench",
          "eye_expression": "Eyelids briefly closed, brows lifting as she turns",
          "mouth_cue": "Lips part softly in time with speech",
          "exposure_note": "Both hands remain visible at waist height",
          "outfit_anchor_note": "The belt buckle sits just left of center",
          "male_body_visible": false,
          "camera_light_note": "A steady camera catches soft daylight from the right",
          "audio_cue": "Footsteps and quiet room tone"
        }]
      }
    }
  }]
}
```

## 字段与约束

- `cid` 在清单中唯一，只含字母、数字、下划线或连字符。`rotate_mode` 为 `none`、`cw90` 或 `ccw90`。逐片复制清单的段名和方向。`segments` 是从 `s1` 连续编号的对象。每段按 `windows` 原顺序填数组。277 帧通常为三窗，不能拿示例的一窗代替三窗。独立编译可加整数 `window_count`。生产时一定传 `--manifest`。
- `face`、`hair_headwear` 仅用于露脸段。选中闭眼的窗可用 `closed_eye_note` 补充观察到的特征。`skin` 描述真实光照下的自然肤质。`outfit_visual` 供 `visual_045mp` 使用。`prompt_065mp` 必须填非空 `outfit_core` 短语列表，编译器在每窗正文逐项复现并校验。只列实际可见的核心衣件。`no_skirt_words` 可按段覆盖，开启时禁用 dress、skirt、hem 等衣摆词。
- 布尔值使用 JSON 的 `true` 或 `false`。`zero_face=true` 必须选 `prompt_065mp`，将眼神与口型字段省略或留空。用身体与画边的位置描述裁切，全文排除头脸词。`has_male_face` 指同框另一人露脸，`male_body_visible` 指当窗可见另一人的身体。可见部位和遮挡关系写进姿态说明。
- `posture_framing`、`camera_light_note`、`audio_cue` 必填。露脸时另填 `eye_expression`、`mouth_cue`。`wide_shot=true` 时口型最多 15 个英文词，不写牙齿等微观特征。只有真实推进才允许 `allow_push_in=true`。`exposure_note` 和 `outfit_anchor_note` 可省略。不要填模板头、分隔符、全局帧号或对话标签。
- 编译器将事实放在固定位置，按剩余空间选择完整的构图、遮挡、材质与时序约束。过长的必要事实会报错，缩短对应字段再编译。禁止直接对成品做正则补丁。输出为 UTF-8 无 BOM 的 `<cid>_sN.txt` 及 `<cid>_sN_meta.json`，含每窗字符数、方向、服装、必需短语和校验参数。

## 校验契约

每窗 2050–2480 字符，窗间用 `||`。六个标题各一次，依次为 `subject_definitions:`、`summary:`、`retention_analysis:`、`detailed_description:`、`overall_soundscape:`、`non_diegetic_music:`。每窗正文用一次 `[Shot 1]`，露脸时正文必须有 `<Picture 1>`。保留分析中的主体和视频行均含 `attribute_transfer`。

禁词的唯一实现见 [校验器](../scripts/validate_h3_prompts.py)。默认拦截否定词、过饱和妆容、夸张口舌、毛孔强调及固定表情套话。历史文本排障可独立调用 `--allow-pores`、`--allow-static-expr` 或 `--no-dd-pic1-check`。编译和生产均不启用这些例外。重复 `--require-kw` 可逐项检查正文。
