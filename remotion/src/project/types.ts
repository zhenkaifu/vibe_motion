/**
 * ProjectLaunchPlan 强类型契约 + 渲染前校验的唯一事实来源。
 *
 * 与 Python 端 `pipeline/project_director.py::_assemble_plan` 产出的
 * `project_plan.json` 严格一一对应（字段名、可空性、取值集合），
 * 任何一侧新增字段都必须同步这里，避免渲染层拿到 undefined 后静默出空白画面。
 *
 * 本文件只包含类型与纯函数：plan 归一化/校验（assertValidPlan）与
 * 画布尺寸解析（resolveProjectSize）在此定义一次，`Root.tsx` 的
 * calculateMetadata 与渲染组件必须复用，禁止在别处重复定义规则。
 */

/** 5 幕固定结构（顺序不可变）。 */
export type SceneKind = 'hook' | 'code_demo' | 'architecture' | 'ui_showcase' | 'ip_outro';

/** 5 幕的固定顺序；assertValidPlan 按此校验 scenes 的顺序一致性。 */
export const PROJECT_SCENE_SEQUENCE: readonly SceneKind[] = [
  'hook',
  'code_demo',
  'architecture',
  'ui_showcase',
  'ip_outro',
];

/** 音效事件名，与 `sfx_design` / `sound_design` 的可用集合同源。 */
export type SfxName = 'whoosh' | 'typing' | 'click' | 'pop' | 'spark' | 'rise';

/** 单条音效触发点；`frame` 相对所在幕的起始帧。 */
export type SfxEvent = {
  frame: number;
  sfx: SfxName;
};

/** 文案超字数预算的告警条目（供前端标黄提示）。 */
export type PlanWarning = {
  scene_id: string;
  field: 'narration' | 'headline' | 'llm';
  limit: number;
  actual: number;
  code?: string;
  message?: string;
};

/** architecture 幕的模块节点与连线。 */
export type ArchitectureNode = {id: string; label: string};
export type ArchitectureEdge = {from: string; to: string};

/** code_demo 幕的核心代码片段定位信息。 */
export type CodeSnippet = {
  index: number | null;
  language: string;
  filepath: string;
};

export type ProjectScene = {
  id: string;
  kind: SceneKind;
  startFrame: number;
  durationInFrames: number;
  narration: string;
  headline: string;
  payload: Record<string, unknown>;
  events: SfxEvent[];
};

/** code_demo 幕 payload 的具体形状（`payload` 字段的子集视图）。 */
export type CodeDemoPayload = {
  code_snippet: CodeSnippet;
  snippetCount: number;
};

/** architecture 幕 payload 的具体形状。 */
export type ArchitecturePayload = {
  nodes: ArchitectureNode[];
  edges: ArchitectureEdge[];
};

/** ui_showcase 幕 payload：截图素材由审校阶段绑定，此处显式为空。 */
export type UiShowcasePayload = {asset: string | null};

/** ip_outro 幕 payload，与 `project_director._ip_payload` 输出一致。 */
export type IpOutroPayload = {
  displayName: string;
  handle: string;
  tagline: string;
  catchphrase: string;
  cta: string;
  accentColor: string;
  avatarFile: string | null;
};

/** 个人 IP 名片配置，与 `pipeline/ip_profile.py::IPProfile.to_dict` 字段对齐。 */
export type IPBrandConfig = {
  id: string;
  displayName: string;
  handle: string;
  accentColor: string;
  avatarFile: string | null;
  catchphrase?: string;
  cta?: string;
  tagline?: string;
  /**
   * 克隆成功的声纹 id。`pipeline/project_runner.py::_voice_id` 会依次读
   * `audio.voiceId` → `audio.voice_id` → `ipProfile.voiceId`；缺失时克隆型
   * Provider 会明确报「缺少可用的 voice_id」，绝不静默回退系统音色。
   */
  voiceId?: string | null;
  /** 实际克隆成功的 Provider 名（fish_audio / minimax / elevenlabs / local）。 */
  voiceProvider?: string | null;
};

export type AspectRatio = '9:16' | '16:9';

/**
 * 画布尺寸映射：本文件是单一事实来源（single source of truth）。
 * `Root.tsx` 必须从这里 import 复用，禁止再另行定义一份，避免规则漂移。
 */
export const ASPECT_RATIO_SIZE = {
  '9:16': {width: 1080, height: 1920},
  '16:9': {width: 1920, height: 1080},
} as const;

/** `ProjectScene.kind` 的合法取值集合（与 `SceneKind` / `PROJECT_SCENE_SEQUENCE` 同源）。 */
export const SCENE_KINDS: readonly SceneKind[] = PROJECT_SCENE_SEQUENCE;

/** plan.metadata 缺失时的统一错误文案（resolveProjectSize / assertValidPlan 共用）。 */
export const ERR_PROJECT_PLAN_METADATA =
  'E_PROJECT_PLAN_METADATA: plan.metadata 缺失，无法确定 ProjectLaunchVideo 的画布尺寸与总帧数。';

const isPositiveNumber = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value > 0;

const isNonNegativeInteger = (value: unknown): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= 0;

const isPositiveInteger = (value: unknown): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value > 0;

/** 草案来源：llm 表示 DeepSeek 生成，rule 表示未配 Key / 调用失败时的规则草案。 */
export type DraftSource = 'llm' | 'rule';

export type ProjectLaunchMetadata = {
  fps: number;
  width: number;
  height: number;
  aspectRatio: AspectRatio;
  totalFrames: number;
  durationSeconds?: number;
  draftSource?: DraftSource;
  /** Python 端同时写出的下划线别名，保留以便前置端读取。 */
  draft_source?: DraftSource;
  warnings?: PlanWarning[];
};

export type ProjectSummary = {
  name: string;
  tagline: string;
  techStack: string[];
  /** 被分析的本地仓库绝对路径。 */
  root?: string;
};

export type ProjectAudio = {
  voiceoverFile: string | null;
  sfxFile: string | null;
  bgmFile: string | null;
  voiceProvider: string;
  /** 与 `ipProfile.voiceId` 同源，供配音阶段换取克隆声纹。 */
  voiceId?: string | null;
};

export type ProjectLaunchPlan = {
  metadata: ProjectLaunchMetadata;
  project: ProjectSummary;
  ipProfile: IPBrandConfig;
  audio: ProjectAudio;
  scenes: ProjectScene[];
};

/** ProjectLaunchVideo 组件的 props 契约。 */
export type ProjectLaunchVideoProps = {plan: ProjectLaunchPlan};

/**
 * 按 `plan.metadata.aspectRatio` 解析画布尺寸：
 * 竖屏 9:16 → 1080×1920，横屏 16:9 → 1920×1080。
 *
 * `aspectRatio` 由 Python 端写入 JSON，运行时不受 TS 约束，因此必须兜底：
 * 1. 命中常量映射 → 用常量尺寸（若 metadata.width/height 同为合法正数但与常量不一致，
 *    视为自相矛盾的 plan，抛 E_PROJECT_PLAN_SIZE_CONFLICT，不静默降级到常量尺寸）；
 * 2. 未命中但 `metadata.width/height` 为正数 → 回退到显式宽高；
 * 3. 都不成立 → 抛带错误码的中文 Error，避免解构 undefined 的裸 TypeError。
 */
export const resolveProjectSize = (metadata: ProjectLaunchMetadata | null | undefined) => {
  if (!metadata) {
    throw new Error(ERR_PROJECT_PLAN_METADATA);
  }

  const {aspectRatio, width, height} = metadata;
  const size = (ASPECT_RATIO_SIZE as Record<string, {width: number; height: number} | undefined>)[
    String(aspectRatio)
  ];

  if (size) {
    // 命中常量时不能静默忽略 width/height：二者同源（Python 端按同一张表写入），
    // 一旦冲突说明 plan 自相矛盾，显式报错优于悄悄按常量尺寸渲染。
    if (
      isPositiveNumber(width) &&
      isPositiveNumber(height) &&
      (width !== size.width || height !== size.height)
    ) {
      throw new Error(
        `E_PROJECT_PLAN_SIZE_CONFLICT: plan.metadata.aspectRatio（=${JSON.stringify(
          aspectRatio,
        )}）对应常量尺寸 ${size.width}×${size.height}，与 metadata.width/height（=${String(
          width,
        )}×${String(height)}）不一致，无法确定画布尺寸。`,
      );
    }

    return size;
  }

  if (isPositiveNumber(width) && isPositiveNumber(height)) {
    return {width, height};
  }

  throw new Error(
    `E_PROJECT_PLAN_ASPECT_RATIO: plan.metadata.aspectRatio 非法或缺失（=${
      aspectRatio === undefined ? 'undefined' : JSON.stringify(aspectRatio)
    }），且无法回退到 metadata.width/height（=${String(width)}×${String(
      height,
    )}）。允许的 aspectRatio：${Object.keys(ASPECT_RATIO_SIZE).join(' | ')}。`,
  );
};

/**
 * 渲染前 plan 校验（唯一入口，calculateMetadata 与渲染组件共用）：
 * 不合契约直接抛出带错误码的中文 Error，绝不让非法 `plan` 静默渲染成空白画面。
 *
 * 校验不变量：
 * - plan / metadata 存在；
 * - fps 为正数（允许 29.97 这类非整数帧率）、totalFrames 为正整数（E_PROJECT_PLAN_TIMING），
 *   因为 totalFrames 要与整数帧和做严格相等比对；
 * - scenes 非空且恰好为 5 幕，kind 与 PROJECT_SCENE_SEQUENCE 顺序一致；
 * - 每幕 startFrame 为非负整数、durationInFrames 为正整数，且幕间无缝衔接，
 *   最后一幕的结束帧严格覆盖 totalFrames（E_PROJECT_PLAN_SCENE_TIMING）。
 */
export const assertValidPlan = (plan: ProjectLaunchPlan | null | undefined): ProjectLaunchPlan => {
  if (!plan) {
    throw new Error('E_PROJECT_PLAN_MISSING: 缺少 plan props，无法渲染 ProjectLaunchVideo。');
  }

  const {metadata, scenes} = plan;

  if (!metadata) {
    throw new Error(ERR_PROJECT_PLAN_METADATA);
  }

  if (!isPositiveInteger(metadata.totalFrames) || !isPositiveNumber(metadata.fps)) {
    throw new Error(
      `E_PROJECT_PLAN_TIMING: plan.metadata.totalFrames（=${String(
        metadata.totalFrames,
      )}）或 fps（=${String(
        metadata.fps,
      )}）非法，totalFrames 必须为正整数（要与各幕帧和严格相等），fps 必须为正数。`,
    );
  }

  if (!scenes || scenes.length === 0) {
    throw new Error('E_PROJECT_PLAN_NO_SCENES: plan.scenes 为空，渲染结果将是空白画面，已中止。');
  }

  if (scenes.length !== PROJECT_SCENE_SEQUENCE.length) {
    throw new Error(
      `E_PROJECT_PLAN_SCENE_COUNT: plan.scenes 必须为 5 幕（hook→code_demo→architecture→ui_showcase→ip_outro），实际为 ${scenes.length} 幕。`,
    );
  }

  scenes.forEach((scene, index) => {
    const expectedKind = PROJECT_SCENE_SEQUENCE[index];

    if (!scene || scene.kind !== expectedKind) {
      throw new Error(
        `E_PROJECT_PLAN_SCENE_KIND: plan.scenes[${index}].kind 必须为「${expectedKind}」（5 幕顺序固定），实际为 ${
          scene ? String(scene.kind) : 'null'
        }。`,
      );
    }

    if (!isNonNegativeInteger(scene.startFrame) || !isPositiveInteger(scene.durationInFrames)) {
      throw new Error(
        `E_PROJECT_PLAN_SCENE_TIMING: plan.scenes[${index}]（${scene.id}）的 startFrame/durationInFrames 非法（=${String(
          scene.startFrame,
        )}/${String(
          scene.durationInFrames,
        )}），startFrame 必须为非负整数，durationInFrames 必须为正整数（后续要与 totalFrames 严格比帧）。`,
      );
    }

    if (index > 0) {
      const previousEnd = scenes[index - 1].startFrame + scenes[index - 1].durationInFrames;
      if (scene.startFrame !== previousEnd) {
        throw new Error(
          `E_PROJECT_PLAN_SCENE_TIMING: plan.scenes[${index}]（${scene.id}）的 startFrame（=${scene.startFrame}）与上一幕结束帧（=${previousEnd}）不衔接，幕间必须无缝连续。`,
        );
      }
    }
  });

  const lastScene = scenes[scenes.length - 1];
  const coveredFrames = lastScene.startFrame + lastScene.durationInFrames;
  if (coveredFrames !== metadata.totalFrames) {
    throw new Error(
      `E_PROJECT_PLAN_SCENE_TIMING: 5 幕帧覆盖（startFrame + durationInFrames 之和 = ${coveredFrames}）与 plan.metadata.totalFrames（=${metadata.totalFrames}）不一致。`,
    );
  }

  return plan;
};
