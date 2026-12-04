#!/usr/bin/env python3
"""Unit tests for the agentic-ui-system deterministic gates and tools.

Covers the six interception categories demanded by blueprint 05 (M1), the
deterministic token compilation drift, the ``@ui-staging`` census partition,
the 0/1 order retrieval ladder, the asset board idempotency and the consumer
side ratchet gate.

Run:
    python3 -S -B skills/ui-design-system/scripts/test_ui_gates.py -v

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import datetime as _dt
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from json_schema import validate_instance  # noqa: E402
from scan_ui_usage import build_snapshot  # noqa: E402
from token_compiler import (  # noqa: E402
    build_outputs,
    check_outputs,
    load_universe,
    write_outputs,
)
from ui_registry import (  # noqa: E402
    check_library,
    extract_library,
    get_component,
    load_registry,
    render_index,
    render_registry,
    search,
    write_library,
)
from validate_consumer_diff import validate_consumer_diff  # noqa: E402
from validate_ui_gates import (  # noqa: E402
    validate_gate_0,
    validate_gate_1,
    validate_gate_2,
    validate_gate_2_diff,
    validate_gate_3,
    validate_gate_4,
    validate_gate_5,
)

NODE_AVAILABLE = shutil.which("node") is not None
ASSET_BOARD = SCRIPTS_DIR / "asset_board.py"

# ---------------------------------------------------------------------------
# fixture data
# ---------------------------------------------------------------------------

CONSTITUTION = {
    "schema_version": "2.0",
    "project_name": "OpsConsole",
    "tier": "standard",
    "positioning": {
        "target_users": "高频处理订单与审批的运营人员",
        "alternatives": ["通用低密度模板后台", "电子表格手工核对"],
        "priority_tradeoff": "优先保障高密度扫读效率与高后果操作零误触，放弃装饰性留白与炫技动效",
    },
    "stance": {
        "relation_verb": "先排清事实与前置条件，把确认与回退权交还给操作者",
        "primary_trait": "克制、精确、低视觉噪声",
        "secondary_trait": "清晰引导与适度人文提示",
        "conflict_yield_rule": "进入表单报错、高后果确认与未知态时，装饰与补充性格无条件归零",
    },
    "core_mechanism": {
        "tension": "高信息密度 vs 视觉压迫与误操作风险",
        "mechanism_name": "1px 秩序骨架 + 显式状态阀门",
        "verbal_projection": "零修辞实词按钮，前后台统一状态词典",
        "visual_projection": "冷灰 Slate 基底 + 1px 结构细边框 + 等宽数字",
        "ritual_projection": "高后果操作强制同屏等权呈现确认与取消，未知态禁止假成功",
    },
    "surfaces": [
        {"id": "workspace", "intensity": "productive", "default_density": "compact"},
        {"id": "portal", "intensity": "transitional", "default_density": "comfortable"},
    ],
    "coupling_level": "S-1",
    "themes": ["light", "dark"],
    "default_theme": "light",
    "visual_parameters": {
        "neutral_bias": "cool-slate",
        "accent_hue": "restrained-indigo",
        "accent_area_cap_percent": 10,
        "elevation_strategy": "1px-border-first",
        "radius_scale": "moderate-6px",
        "typography_base_px": 14,
        "tabular_nums_required": True,
    },
    "negative_rules": [
        "禁止在按钮或卡片大面积使用线性渐变或高饱和填充（单屏高饱和面积 < 10%）",
        "禁止在组件源码中直接硬编码 #hex、rgb() 或 Tailwind 任意色值逃逸",
        "禁止在高后果操作确认框中弱化或隐藏取消/拒绝入口",
        "禁止用占位符或理想短文本代替真实长条款验收版式",
    ],
    "status": "frozen",
    "evidence_level": "L-Complete",
}

PRIMITIVE_TOKENS = {
    "color": {
        "white": {"$type": "color", "$value": "#ffffff"},
        "slate": {
            "50": {"$type": "color", "$value": "#f8fafc"},
            "100": {"$type": "color", "$value": "#f1f5f9"},
            "300": {"$type": "color", "$value": "#cbd5e1"},
            "400": {"$type": "color", "$value": "#94a3b8"},
            "500": {"$type": "color", "$value": "#64748b"},
            "600": {"$type": "color", "$value": "#475569"},
            "700": {"$type": "color", "$value": "#334155"},
            "800": {"$type": "color", "$value": "#1e293b"},
            "900": {"$type": "color", "$value": "#0f172a"},
        },
        "indigo": {
            "300": {"$type": "color", "$value": "#a5b4fc"},
            "400": {"$type": "color", "$value": "#818cf8"},
            "600": {"$type": "color", "$value": "#4f46e5"},
            "700": {"$type": "color", "$value": "#4338ca"},
        },
        "green": {
            "50": {"$type": "color", "$value": "#f0fdf4"},
            "300": {"$type": "color", "$value": "#4ade80"},
            "700": {"$type": "color", "$value": "#15803d"},
            "900": {"$type": "color", "$value": "#14532d"},
        },
        "amber": {
            "50": {"$type": "color", "$value": "#fffbeb"},
            "300": {"$type": "color", "$value": "#fcd34d"},
            "800": {"$type": "color", "$value": "#92400e"},
            "900": {"$type": "color", "$value": "#78350f"},
        },
        "red": {
            "50": {"$type": "color", "$value": "#fef2f2"},
            "300": {"$type": "color", "$value": "#fca5a5"},
            "700": {"$type": "color", "$value": "#b91c1c"},
            "900": {"$type": "color", "$value": "#7f1d1d"},
        },
        "sky": {
            "50": {"$type": "color", "$value": "#f0f9ff"},
            "300": {"$type": "color", "$value": "#7dd3fc"},
            "800": {"$type": "color", "$value": "#075985"},
            "900": {"$type": "color", "$value": "#0c4a6e"},
        },
    },
    "space": {"4": {"$type": "dimension", "$value": "16px"}},
    "radius": {"md": {"$type": "dimension", "$value": "6px"}},
}

SEMANTIC_LIGHT_TOKENS = {
    "bg": {
        "canvas": {"$type": "color", "$value": "{color.slate.50}"},
        "surface": {"$type": "color", "$value": "{color.white}"},
        "subtle": {"$type": "color", "$value": "{color.slate.100}"},
    },
    "fg": {
        "primary": {"$type": "color", "$value": "{color.slate.900}"},
        "secondary": {"$type": "color", "$value": "{color.slate.700}"},
        "muted": {"$type": "color", "$value": "{color.slate.600}"},
    },
    "border": {
        "default": {"$type": "color", "$value": "{color.slate.500}"},
        "focus": {"$type": "color", "$value": "{color.indigo.600}"},
    },
    "accent": {
        "primary": {
            "bg": {"$type": "color", "$value": "{color.indigo.600}"},
            "fg": {"$type": "color", "$value": "{color.white}"},
            "hover": {"$type": "color", "$value": "{color.indigo.700}"},
        }
    },
    "status": {
        "success": {
            "bg": {"$type": "color", "$value": "{color.green.50}"},
            "fg": {"$type": "color", "$value": "{color.green.700}"},
        },
        "warning": {
            "bg": {"$type": "color", "$value": "{color.amber.50}"},
            "fg": {"$type": "color", "$value": "{color.amber.800}"},
        },
        "danger": {
            "bg": {"$type": "color", "$value": "{color.red.50}"},
            "fg": {"$type": "color", "$value": "{color.red.700}"},
        },
        "info": {
            "bg": {"$type": "color", "$value": "{color.sky.50}"},
            "fg": {"$type": "color", "$value": "{color.sky.800}"},
        },
        "unknown": {
            "bg": {"$type": "color", "$value": "{color.slate.100}"},
            "fg": {"$type": "color", "$value": "{color.slate.700}"},
        },
    },
}

SEMANTIC_DARK_TOKENS = {
    "bg": {
        "canvas": {"$type": "color", "$value": "{color.slate.900}"},
        "surface": {"$type": "color", "$value": "{color.slate.700}"},
        "subtle": {"$type": "color", "$value": "{color.slate.800}"},
    },
    "fg": {
        "primary": {"$type": "color", "$value": "{color.slate.50}"},
        "secondary": {"$type": "color", "$value": "{color.slate.300}"},
        "muted": {"$type": "color", "$value": "{color.slate.400}"},
    },
    "border": {
        "default": {"$type": "color", "$value": "{color.slate.400}"},
        "focus": {"$type": "color", "$value": "{color.indigo.400}"},
    },
    "accent": {
        "primary": {
            "bg": {"$type": "color", "$value": "{color.indigo.400}"},
            "fg": {"$type": "color", "$value": "{color.slate.900}"},
            "hover": {"$type": "color", "$value": "{color.indigo.300}"},
        }
    },
    "status": {
        "success": {
            "bg": {"$type": "color", "$value": "{color.green.900}"},
            "fg": {"$type": "color", "$value": "{color.green.300}"},
        },
        "warning": {
            "bg": {"$type": "color", "$value": "{color.amber.900}"},
            "fg": {"$type": "color", "$value": "{color.amber.300}"},
        },
        "danger": {
            "bg": {"$type": "color", "$value": "{color.red.900}"},
            "fg": {"$type": "color", "$value": "{color.red.300}"},
        },
        "info": {
            "bg": {"$type": "color", "$value": "{color.sky.900}"},
            "fg": {"$type": "color", "$value": "{color.sky.300}"},
        },
        "unknown": {
            "bg": {"$type": "color", "$value": "{color.slate.800}"},
            "fg": {"$type": "color", "$value": "{color.slate.300}"},
        },
    },
}

INTENSITY_TOKENS = {
    "expressive": {"decorative": {"opacity": {"$type": "number", "$value": 1}}},
    "transitional": {"decorative": {"opacity": {"$type": "number", "$value": 0.6}}},
    "productive": {"decorative": {"opacity": {"$type": "number", "$value": 0}}},
}

DENSITY_TOKENS = {
    "compact": {"control": {"height": {"$type": "dimension", "$value": "28px"}}},
    "comfortable": {"control": {"height": {"$type": "dimension", "$value": "32px"}}},
    "spacious": {"control": {"height": {"$type": "dimension", "$value": "40px"}}},
}

COMPONENT_TOKENS = {
    "table": {"header": {"bg": {"$type": "color", "$value": "{color.slate.100}"}}},
    "card": {"content": {"minHeight": {"$value": "auto"}}},
}

BRAND_TOKENS = {
    "accent": {
        "primary": {
            "bg": {"$type": "color", "$value": "{color.indigo.700}"},
            "fg": {"$type": "color", "$value": "{color.white}"},
            "hover": {"$type": "color", "$value": "{color.indigo.600}"},
        }
    }
}

UI_BUTTON_VUE = """<script setup lang="ts">
/**
 * @layer L1
 * @surface portal,workspace
 * @useWhen 需要一个明确的操作按钮入口时使用（提交审批、保存草稿）。
 * @avoidWhen 仅用于次要动作时改用 variant="secondary"，同屏不得出现两个 primary。
 * @rules 1. 同屏至多一个 variant="primary"。
 * @rules 2. 高后果操作必须显式给出确认文案，不得使用模糊默认词。
 * @do <UiButton variant="primary" @click="submit">提交审批</UiButton>
 * @dont <UiButton variant="primary">确定</UiButton>
 */
import { computed, useAttrs } from 'vue';

import { cn } from '../../lib/cn';

interface Props {
  /** 外观档位 */
  variant?: 'primary' | 'secondary' | 'ghost';
  /** 尺寸档位 */
  size?: 'sm' | 'md' | 'lg';
  /** 禁用态 */
  disabled?: boolean;
  /** 加载态 */
  loading?: boolean;
  /** 表达强度 */
  intensity?: 'expressive' | 'transitional' | 'productive';
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'primary',
  size: 'md',
  disabled: false,
  loading: false,
  intensity: 'productive',
});

const emit = defineEmits<{
  click: [payload: MouseEvent];
}>();

defineSlots<{
  default(): unknown;
  icon?(): unknown;
}>();

defineOptions({ inheritAttrs: false });

const attrs = useAttrs();

const base = 'inline-flex items-center gap-2 rounded-md border border-default px-3';

const protectedStates = 'disabled:opacity-50 disabled:cursor-not-allowed';

const classes = computed(() =>
  cn(base, attrs.class as string | undefined, protectedStates),
);
</script>

<template>
  <button
    type="button"
    :class="classes"
    :disabled="disabled || loading"
    :aria-busy="loading ? 'true' : undefined"
    data-state="idle"
    @click="emit('click', $event)"
  >
    <slot name="icon" />
    <slot />
  </button>
</template>
"""

UI_CARD_VUE = """<script setup lang="ts">
/**
 * @layer L3
 * @surface workspace
 * @useWhen 需要把一组信息装进可折叠容器时使用。
 * @avoidWhen 需要整块铺满列表时改用 UiTable，不要把卡片瀑布流当列表用。
 * @rules 1. 卡片内不得塞入超过 40% 面积的主色块。
 * @rules 2. 长条款容器必须允许纵向弹性增高。
 * @do <UiCard><template #title>审批单</template></UiCard>
 * @dont <UiCard class="h-40 overflow-hidden">长条款</UiCard>
 */
import { computed, useAttrs } from 'vue';

import { cn } from '../../lib/cn';

interface Props {
  /** 卡片标题 */
  title?: string;
  /** 是否去掉内边距 */
  padded?: boolean;
  /** 是否显示阴影 */
  elevated?: boolean;
  /** 表达强度 */
  intensity?: 'expressive' | 'transitional' | 'productive';
}

const props = withDefaults(defineProps<Props>(), {
  title: '',
  padded: true,
  elevated: false,
  intensity: 'productive',
});

defineSlots<{
  default(): unknown;
  title?(): unknown;
  footer?(): unknown;
}>();

defineOptions({ inheritAttrs: false });

const attrs = useAttrs();

const base = 'rounded-md border border-default bg-surface';

const protectedStates = 'aria-busy:opacity-60';

const classes = computed(() =>
  cn(base, attrs.class as string | undefined, protectedStates),
);
</script>

<template>
  <section :class="classes" data-state="idle">
    <header v-if="title" class="border-b border-default px-3 py-2">
      <slot name="title">{{ title }}</slot>
    </header>
    <div class="p-3">
      <slot />
    </div>
    <footer v-if="$slots.footer" class="border-t border-default px-3 py-2">
      <slot name="footer" />
    </footer>
  </section>
</template>
"""

UI_BADGE_VUE = """<script setup lang="ts">
/**
 * @useWhen 需要给对象附加一个只读状态标签时使用。
 * @avoidWhen 需要可交互筛选时请改用 UiButton，不要用标签冒充按钮。
 * @rules 1. 标签只承载状态，不得承载动作。
 * @do <UiBadge tone="info">处理中</UiBadge>
 * @dont <UiBadge @click="refresh">刷新</UiBadge>
 */
import { computed, useAttrs } from 'vue';

import { cn } from '../../lib/cn';

interface Props {
  /** 语义色调 */
  tone?: 'success' | 'warning' | 'danger' | 'info' | 'unknown';
}

const props = withDefaults(defineProps<Props>(), {
  tone: 'unknown',
});

defineOptions({ inheritAttrs: false });

const attrs = useAttrs();

const base = 'inline-flex items-center rounded-md border border-default px-2';

const protectedStates = 'aria-disabled:opacity-60';

const classes = computed(() =>
  cn(base, attrs.class as string | undefined, protectedStates),
);
</script>

<template>
  <span :class="classes" data-state="idle"><slot /></span>
</template>
"""

CN_TS = """import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

/** cn() 是组件库内唯一的类名合并封装。 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
"""

INDEX_TS = """export { default as UiBadge } from './components/UiBadge/UiBadge.vue';
export { default as UiButton } from './components/UiButton/UiButton.vue';
export { default as UiCard } from './components/UiCard/UiCard.vue';
export { cn } from './lib/cn';
"""

PLAYWRIGHT_SPEC = """import { test, expect } from '@playwright/test';

test('stress long multi condition content', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('[data-testid="long"]')).toBeVisible();
});

test('stress short empty content', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('[data-testid="short"]')).toBeVisible();
});

test('stress narrow 320px viewport with dark theme', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto('/');
  await expect(page.locator('body')).not.toHaveCSS('overflow-x', 'scroll');
});
"""

REVIEW_FIRST_TAKE = {
    "stage": "P6",
    "blind_context": {
        "phase": "first_take",
        "instance_label": "盲审首感·first",
        "read_author_explanation": False,
        "read_source_code": False,
        "independent_context": True,
    },
    "findings": [],
    "blocking": 0,
    "evidence_level": "L-Complete",
    "mode": "bootstrap",
    "tier": "standard",
    "date": "2026-01-01",
    "gates_executed": ["0", "1", "2", "3"],
    "artifacts": ["ui-system/components/reports/visual/button.png"],
}

REVIEW_TRACE = {
    "stage": "P6",
    "blind_context": {
        "phase": "trace_counterexample",
        "instance_label": "盲审核验·trace",
        "read_author_explanation": True,
        "read_source_code": True,
        "independent_context": True,
    },
    "findings": [
        {
            "severity": "blocking",
            "where": "UiButton 焦点态",
            "what": "键盘焦点环缺失导致键盘用户看不到焦点位置",
            "evidence": "reports/visual/button.png",
            "status": "fixed",
        }
    ],
    "blocking": 0,
    "evidence_level": "L-Complete",
    "mode": "bootstrap",
    "tier": "standard",
    "date": "2026-01-02",
}

REVIEW_ADOPTION = {
    "stage": "P7",
    "blind_context": {
        "phase": "adoption",
        "instance_label": "消费盲测·adoption",
        "read_author_explanation": False,
        "read_source_code": False,
        "independent_context": True,
    },
    "findings": [],
    "blocking": 0,
    "evidence_level": "E-Complete",
    "mode": "bootstrap",
    "tier": "standard",
    "date": "2026-01-02",
}

REVIEW_FRESH_FINAL = {
    "stage": "P6",
    "blind_context": {
        "phase": "fresh_final",
        "instance_label": "盲审终验·fresh",
        "read_author_explanation": True,
        "read_source_code": True,
        "independent_context": True,
    },
    "findings": [],
    "blocking": 0,
    "evidence_level": "E-Complete",
    "mode": "bootstrap",
    "tier": "standard",
    "date": "2026-01-03",
}

REVIEW_SHORT_NOTE = """# 2026-01-03 首轮盲审与消费盲测短说明

- 证据等级：Internal E-Complete（Playwright 三料灌测 + axe-core 零 critical/serious + 双阶段盲审 + 非原作者盲测）
- major 迁移指引：本轮无 major 变更
- Gate 4 承担方式：bootstrap 完整车道，Gate 4 由双阶段盲审与消费盲测直接承担
- 证据：`ui-system/components/reports/visual/button.png`
"""

EXCEPTIONS_MD = """# 例外探针

## EX-001 历史批量导入页的极端密度

1. 触发缺口：UiTable 在 320px 下无法承载历史批量导入的九列字段。
2. 临时突破与死守不变量：允许业务页改用紧凑密度；死守对比度 ≥ 4.5:1、键盘可达与拒绝入口同屏等权。
3. 适用范围与转正阈值：仅限批量导入模块，有效期至 2099-12-31。
"""

RETIRED_LEDGER_MD = """# 退役墓碑

| 组件名 | 退役原因 | 替代方案 | 归档 Commit |
| --- | --- | --- | --- |
| UiOldPager | 分页语义被 UiPager 内建分页取代 | UiPager | 0000000 |
"""

ASSETS_MD = """# Assets

| asset | summary | path |
| --- | --- | --- |
| ui-spec | Design constitution, visual language, and tokens | `ui-system/spec/` |
| component-library | Vue 3 components and usage | `ui-system/components/` |
"""

CONSUMER_LIST_PAGE = """<script setup lang="ts">
import { UiButton } from '@/ui';
import { UiCard } from '@/ui';
</script>

<template>
  <UiCard title="筛选列表页">
    <UiButton variant="primary" size="md" @click="apply">应用筛选</UiButton>
  </UiCard>
</template>
"""

CONSUMER_STAGING_PAGE = """<!-- @ui-staging -->
<script setup lang="ts">
import { UiButton } from '@/ui';
</script>

<template>
  <UiButton variant="ghost">临时通道</UiButton>
</template>
"""

CONSUMER_LOCAL_COMPONENT = """<template>
  <div class="local-table">野生替代品</div>
</template>
"""


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, payload: object) -> None:
    _write(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _component_states() -> list:
    """The full 11 state matrix used by the fixture components."""
    def state(name, behavior=None, reason=None):
        return {
            "name": name,
            "applicable": reason is None,
            "behavior": behavior or f"本组件不适用 {name} 状态",
            "not_applicable_reason": reason,
        }

    return [
        state("default", "默认静态呈现，对齐当前密度与表达强度"),
        state("hover", "仅消费语义 Token，不改变盒模型"),
        state("focus-visible", "强制可见焦点环 --ui-border-focus"),
        state("active", "按压反馈，不改变盒模型尺寸"),
        state("disabled", "阻断点击并设置原生 disabled 属性"),
        state("loading", "aria-busy=true 且按钮宽度保持稳定"),
        state("error", "aria-invalid=true 并配合图标或文字表达错误"),
        state("empty", reason="该组件自身不渲染集合，无空态插槽"),
        state("unknown", "结果未知时呈现待核实提示，禁止播放成功动效"),
        state("rejection", reason="该组件不承担高后果确认决策"),
        state("overflow", "长文案弹性增高，禁止写死高度导致截断"),
    ]


def _component_spec() -> dict:
    return {
        "schema_version": "2.0",
        "project_name": "OpsConsole",
        "tier": "standard",
        "surfaces": ["portal", "workspace"],
        "intensity_matrix": {
            "expressive": {
                "allowed_decorations": ["品牌图形"],
                "content_area_min_percent": 40,
                "red_lines": ["装饰图形不得挤压核心文案可读性"],
            },
            "transitional": {
                "allowed_decorations": ["分区卡片", "页眉标识"],
                "content_area_min_percent": 60,
                "red_lines": ["禁止每页重复塞入全屏大图制造视觉噪音"],
            },
            "productive": {
                "allowed_decorations": [],
                "content_area_min_percent": 85,
                "red_lines": ["装饰图形必须退场为 1px 细线与状态胶囊"],
            },
        },
        "components": [
            {
                "name": "UiButton",
                "layer": "L1",
                "slot": "Button",
                "props": [
                    {"name": "variant", "ts_type": "'primary' | 'secondary' | 'ghost'", "required": False, "description": "外观档位"},
                    {"name": "size", "ts_type": "'sm' | 'md' | 'lg'", "required": False, "description": "尺寸档位"},
                    {"name": "disabled", "ts_type": "boolean", "required": False, "description": "禁用态"},
                    {"name": "loading", "ts_type": "boolean", "required": False, "description": "加载态"},
                    {"name": "intensity", "ts_type": "'expressive' | 'transitional' | 'productive'", "required": False, "description": "表达强度"},
                ],
                "events": [
                    {"name": "click", "payload": "MouseEvent", "description": "用户点击时触发"}
                ],
                "slots": [
                    {"name": "default", "description": "按钮文案", "scoped": False},
                    {"name": "icon", "description": "前置图标", "scoped": False},
                ],
                "aria": {
                    "role": "button",
                    "aria_attributes": ["aria-busy", "aria-disabled"],
                    "keyboard_contract": "Tab 可达，Enter 与 Space 触发",
                    "focus_visible_ring": True,
                },
                "states": _component_states(),
                "role_volume": [
                    {"role": "identity", "score": 1},
                    {"role": "personality", "score": 1},
                    {"role": "reading", "score": 2},
                    {"role": "action", "score": 5},
                ],
                "props_budget": {"limit": 8, "current": 5, "over_limit": False},
                "rules": ["同屏至多一个 variant=primary 的按钮"],
                "dependencies": [
                    {"name": "clsx", "kind": "external", "note": "条件类名拼接"},
                    {"name": "tailwind-merge", "kind": "external", "note": "Tailwind 冲突类消解"},
                ],
                "write_path": "src/components/UiButton/",
            },
            {
                "name": "UiCard",
                "layer": "L3",
                "slot": "Card",
                "props": [
                    {"name": "title", "ts_type": "string", "required": False, "description": "卡片标题"},
                    {"name": "padded", "ts_type": "boolean", "required": False, "description": "是否保留内边距"},
                    {"name": "elevated", "ts_type": "boolean", "required": False, "description": "是否使用阴影层次"},
                    {"name": "intensity", "ts_type": "'expressive' | 'transitional' | 'productive'", "required": False, "description": "表达强度"},
                ],
                "events": [],
                "slots": [
                    {"name": "default", "description": "卡片正文", "scoped": False},
                    {"name": "title", "description": "卡片标题区", "scoped": False},
                    {"name": "footer", "description": "卡片操作区", "scoped": False},
                ],
                "aria": {
                    "role": "region",
                    "aria_attributes": ["aria-labelledby"],
                    "keyboard_contract": "内部控件各自可聚焦，Tab 顺序按视觉顺序",
                    "focus_visible_ring": True,
                },
                "states": _component_states(),
                "role_volume": [
                    {"role": "identity", "score": 2},
                    {"role": "personality", "score": 1},
                    {"role": "reading", "score": 4},
                    {"role": "action", "score": 2},
                ],
                "props_budget": {"limit": 12, "current": 4, "over_limit": False},
                "rules": ["卡片内不得塞入超过 40% 面积的主色块"],
                "dependencies": [
                    {"name": "clsx", "kind": "external", "note": "条件类名拼接"},
                ],
                "write_path": "src/components/UiCard/",
            },
        ],
        "recipes": [
            {
                "name": "filter-list-page",
                "description": "高频筛选列表页的标准拼装范例",
                "write_path": "src/recipes/filter-list.md",
                "components": ["UiButton", "UiCard"],
                "surface": "workspace",
                "use_case": "带多条件筛选的密集数据列表页",
            }
        ],
    }


def _glossary() -> dict:
    return {
        "schema_version": "2.0",
        "project_name": "OpsConsole",
        "status_terms": [
            {
                "term": "结果未知",
                "color_token_ref": "status.unknown.bg",
                "forbidden_synonyms": ["未知", "失败"],
                "surfaces": ["workspace"],
                "scene": "弱网提交后结果未明时的统一说法",
            },
            {
                "term": "待确认",
                "color_token_ref": "status.warning.bg",
                "forbidden_synonyms": ["待审核"],
                "surfaces": ["portal", "workspace"],
                "scene": "审批流转中的中间态",
            },
        ],
        "action_labels": [
            {"verb": "提交", "object": "审批", "forbidden": ["确定", "好的"]},
            {"verb": "暂不", "object": "删除", "forbidden": ["取消"]},
        ],
        "conflict_scene_policy": {
            "entry_triggers": ["amount", "permission", "irreversible_delete", "error_copy"],
            "mode": "zero_rhetoric",
            "rules": ["取消与拒绝入口必须与主按钮同屏等权可达"],
        },
        "global_decisions": [
            {"id": "GD-01", "rule": "同屏仅允许 1 个 primary 按钮", "rationale": "避免决策焦点分裂"},
        ],
    }


def build_fixture(root: Path) -> dict:
    """Materialise a complete, gate-clean sample project."""
    spec_dir = root / "ui-system" / "spec"
    components_dir = root / "ui-system" / "components"

    _write_json(spec_dir / "00-design-constitution.json", CONSTITUTION)
    _write_json(spec_dir / "01-verbal-glossary.json", _glossary())
    _write_json(spec_dir / "02-component-spec.json", _component_spec())

    tokens_dir = spec_dir / "tokens"
    _write_json(tokens_dir / "primitive.tokens.json", PRIMITIVE_TOKENS)
    _write_json(tokens_dir / "semantic.light.tokens.json", SEMANTIC_LIGHT_TOKENS)
    _write_json(tokens_dir / "semantic.dark.tokens.json", SEMANTIC_DARK_TOKENS)
    _write_json(tokens_dir / "semantic.intensity.tokens.json", INTENSITY_TOKENS)
    _write_json(tokens_dir / "semantic.density.tokens.json", DENSITY_TOKENS)
    _write_json(tokens_dir / "component.tokens.json", COMPONENT_TOKENS)
    _write_json(tokens_dir / "brands" / "acme.tokens.json", BRAND_TOKENS)

    write_outputs(spec_dir, "standard")

    components_root = components_dir / "src" / "components"
    _write(components_root / "UiButton" / "UiButton.vue", UI_BUTTON_VUE)
    _write_json(
        components_root / "UiButton" / "UiButton.meta.json",
        {
            "name": "UiButton",
            "status": "frozen",
            "replacement": None,
            "removalRelease": None,
            "useWhen": "需要一个明确的操作按钮入口时使用（提交审批、保存草稿）。",
            "avoidWhen": "仅用于次要动作时改用 variant=secondary，不要在同屏堆出多个主按钮。",
            "rules": ["同屏至多一个 variant=primary 的按钮"],
            "aliases": ["ActionButton"],
        },
    )
    _write(components_root / "UiButton" / "UiButton.test.ts", "export const noop = true;\n")
    _write(components_root / "UiButton" / "UiButton.stories.ts", "export const story = true;\n")
    _write(components_root / "UiCard" / "UiCard.vue", UI_CARD_VUE)
    _write_json(
        components_root / "UiCard" / "UiCard.meta.json",
        {
            "name": "UiCard",
            "status": "frozen",
            "replacement": None,
            "removalRelease": None,
            "useWhen": "需要把一组信息装进可折叠容器时使用。",
            "avoidWhen": "需要整块铺满列表时改用 UiTable，不要把卡片瀑布流当列表用。",
            "rules": ["卡片内不得塞入超过 40% 面积的主色块"],
            "aliases": [],
        },
    )
    _write(components_root / "UiBadge" / "UiBadge.vue", UI_BADGE_VUE)
    _write_json(
        components_root / "UiBadge" / "UiBadge.meta.json",
        {
            "name": "UiBadge",
            "status": "deprecated",
            "replacement": "UiTag",
            "removalRelease": "2.0.0",
            "useWhen": "需要给对象附加一个只读状态标签时使用。",
            "avoidWhen": "需要可交互筛选时请改用 UiButton，不要用标签冒充按钮。",
            "rules": ["标签只承载状态，不得承载动作"],
            "aliases": [],
        },
    )
    _write(components_dir / "src" / "lib" / "cn.ts", CN_TS)
    _write(components_dir / "src" / "index.ts", INDEX_TS)
    _write(
        components_dir / "src" / "recipes" / "filter-list.md",
        "# 筛选列表页\n\n标准筛选列表页黄金配方。\n",
    )

    write_library(components_dir)

    _write(components_dir / "exceptions.md", EXCEPTIONS_MD)
    _write(components_dir / "retired-ledger.md", RETIRED_LEDGER_MD)
    _write(components_dir / "reports" / "visual" / "button.png", "png-bytes")
    _write_json(
        components_dir / "reports" / "axe" / "axe-report.json",
        {"violations": [{"id": "color-contrast", "impact": "minor"}]},
    )
    _write(components_dir / "tests" / "stress.spec.ts", PLAYWRIGHT_SPEC)

    notes_dir = spec_dir / "review-notes"
    _write_json(notes_dir / "2026-01-01-first-take.json", REVIEW_FIRST_TAKE)
    _write_json(notes_dir / "2026-01-02-trace.json", REVIEW_TRACE)
    _write_json(notes_dir / "2026-01-02-adoption.json", REVIEW_ADOPTION)
    _write_json(notes_dir / "2026-01-03-fresh-final.json", REVIEW_FRESH_FINAL)
    _write(notes_dir / "2026-01-03-review.md", REVIEW_SHORT_NOTE)
    _write(root / "ASSETS.md", ASSETS_MD)

    _write(root / "src" / "views" / "ListPage.vue", CONSUMER_LIST_PAGE)
    _write(root / "src" / "views" / "StagingPage.vue", CONSUMER_STAGING_PAGE)
    _write(root / "src" / "components" / "LocalTable.vue", CONSUMER_LOCAL_COMPONENT)
    _write(root / "src" / "components" / "UiButton.stories.ts", "export const story = true;\n")
    _write(root / "src" / "components" / "UiButton.test.ts", "export const test = true;\n")
    _write(root / "src" / "showcase" / "ShowcasePage.vue", CONSUMER_LIST_PAGE)

    return {"spec": spec_dir, "components": components_dir, "root": root}


def git_init(root: Path) -> None:
    """Turn the fixture into a git repository with one baseline commit."""
    subprocess.run(["git", "init", "-q"], cwd=str(root), check=True)
    subprocess.run(["git", "config", "user.email", "gate@example.com"], cwd=str(root), check=True)
    subprocess.run(["git", "config", "user.name", "gate"], cwd=str(root), check=True)
    subprocess.run(["git", "config", "commit.gpgsign", "false"], cwd=str(root), check=True)
    subprocess.run(["git", "add", "-A"], cwd=str(root), check=True)
    subprocess.run(["git", "commit", "-qm", "baseline"], cwd=str(root), check=True)


class FixtureTestCase(unittest.TestCase):
    """Base class providing a disposable, gate-clean sample project."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ui-gates-"))
        self.paths = build_fixture(self.tmp / "project")
        self.root: Path = self.paths["root"]
        self.spec_dir: Path = self.paths["spec"]
        self.components_dir: Path = self.paths["components"]

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- helpers ------------------------------------------------------
    def codes(self, result) -> set[str]:
        return {finding.code for finding in result.errors}

    def write_json(self, path: Path, payload: object) -> None:
        _write_json(path, payload)

    def read_json(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 1. the six blueprint interception categories
# ---------------------------------------------------------------------------


class BlueprintInterceptionTests(FixtureTestCase):
    """Blueprint 05 M1: the six interception categories must all be caught."""

    def test_gate0_rejects_vague_constitution(self) -> None:
        constitution = self.read_json(self.spec_dir / "00-design-constitution.json")
        constitution["negative_rules"][0] = "追求现代简约的界面风格，提升美观度"
        self.write_json(self.spec_dir / "00-design-constitution.json", constitution)

        result = validate_gate_0(self.spec_dir)
        self.assertTrue(result.errors, "空泛词宪法必须被拦截")
        self.assertIn("G0-VAGUE-RULE", self.codes(result))

    def test_gate0_rejects_missing_projections(self) -> None:
        constitution = self.read_json(self.spec_dir / "00-design-constitution.json")
        del constitution["core_mechanism"]["ritual_projection"]
        self.write_json(self.spec_dir / "00-design-constitution.json", constitution)

        result = validate_gate_0(self.spec_dir)
        self.assertIn("G0-PROJECTION", self.codes(result))

    def test_gate0_accepts_valid_constitution(self) -> None:
        result = validate_gate_0(self.spec_dir)
        self.assertFalse(result.errors, [finding.message for finding in result.errors])

    def test_gate1_rejects_low_contrast(self) -> None:
        path = self.spec_dir / "tokens" / "semantic.light.tokens.json"
        tokens = self.read_json(path)
        tokens["fg"]["primary"]["$value"] = "{color.slate.400}"
        self.write_json(path, tokens)

        result = validate_gate_1(self.spec_dir, "standard")
        self.assertIn("G1-CONTRAST", self.codes(result))

    def test_gate1_accepts_valid_tokens(self) -> None:
        result = validate_gate_1(self.spec_dir, "standard")
        self.assertFalse(result.errors, [finding.message for finding in result.errors])

    def test_gate2_rejects_missing_unknown_state(self) -> None:
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        spec["components"][0]["states"] = [
            state
            for state in spec["components"][0]["states"]
            if state["name"] != "unknown"
        ]
        self.write_json(path, spec)

        result = validate_gate_2(self.spec_dir, self.components_dir, "standard")
        self.assertIn("G2-STATE-MISSING", self.codes(result))

    def test_gate2_rejects_missing_not_applicable_reason(self) -> None:
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        for state in spec["components"][0]["states"]:
            if state["name"] == "empty":
                state["not_applicable_reason"] = ""
        self.write_json(path, spec)

        result = validate_gate_2(self.spec_dir, self.components_dir, "standard")
        self.assertIn("G2-STATE-INCOMPLETE", self.codes(result))

    def test_gate2_allows_greenfield_bootstrap_without_component_dirs(self) -> None:
        shutil.rmtree(self.components_dir / "src" / "components")
        result = validate_gate_2(self.spec_dir, self.components_dir, "standard")
        self.assertNotIn("G2-WRITE-PATH", self.codes(result))
        self.assertFalse(result.errors, [finding.message for finding in result.errors])

    def test_gate2_does_not_require_unimplemented_write_path(self) -> None:
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        planned = json.loads(json.dumps(spec["components"][1]))
        planned["name"] = "UiPagination"
        planned["write_path"] = "src/components/UiPagination/"
        spec["components"].append(planned)
        self.write_json(path, spec)

        result = validate_gate_2(self.spec_dir, self.components_dir, "standard")
        self.assertNotIn("G2-WRITE-PATH", self.codes(result))

    def test_gate2_diff_rejects_breaking_props(self) -> None:
        git_init(self.root)
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        spec["components"][0]["props"] = [
            prop for prop in spec["components"][0]["props"] if prop["name"] != "variant"
        ]
        self.write_json(path, spec)

        result = validate_gate_2_diff(
            self.root, self.spec_dir, self.components_dir, "HEAD", "iterate"
        )
        self.assertIn("G2D-MAJOR", self.codes(result))

    def test_gate2_diff_allows_approved_major_change(self) -> None:
        git_init(self.root)
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        spec["components"][0]["props"] = [
            prop for prop in spec["components"][0]["props"] if prop["name"] != "variant"
        ]
        self.write_json(path, spec)

        result = validate_gate_2_diff(
            self.root, self.spec_dir, self.components_dir, "HEAD", "iterate", allow_major=True
        )
        self.assertNotIn("G2D-MAJOR", self.codes(result))
        self.assertIn("G2D-MAJOR-APPROVED", {finding.code for finding in result.warnings})

    def test_gate2_diff_classifies_new_optional_prop_as_minor(self) -> None:
        git_init(self.root)
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        spec["components"][0]["props"].append(
            {"name": "compact", "ts_type": "boolean", "required": False, "description": "紧凑模式"}
        )
        self.write_json(path, spec)

        result = validate_gate_2_diff(
            self.root, self.spec_dir, self.components_dir, "HEAD", "iterate"
        )
        self.assertNotIn("G2D-MAJOR", self.codes(result))
        self.assertIn("G2D-MINOR", {finding.code for finding in result.warnings})

    def test_gate2_diff_accepts_snapshot_directory_baseline(self) -> None:
        baseline_spec = self.root / ".ui-baseline" / "ui-system" / "spec"
        shutil.copytree(self.spec_dir, baseline_spec)
        path = self.spec_dir / "02-component-spec.json"
        spec = self.read_json(path)
        spec["components"][0]["props"].append(
            {"name": "compact", "ts_type": "boolean", "required": False, "description": "紧凑模式"}
        )
        self.write_json(path, spec)

        result = validate_gate_2_diff(
            self.root, self.spec_dir, self.components_dir, ".ui-baseline", "iterate"
        )
        self.assertNotIn("G2D-MAJOR", self.codes(result))
        self.assertIn("G2D-MINOR", {finding.code for finding in result.warnings})

    def test_gate3_rejects_bare_hex(self) -> None:
        source = self.components_dir / "src" / "components" / "UiCard" / "UiCard.vue"
        _write(source, source.read_text(encoding="utf-8").replace(
            "const base = 'rounded-md", "const accent = '#ff0000';\nconst base = 'rounded-md"
        ))

        result = validate_gate_3(
            self.spec_dir, self.components_dir, self.root, "standard", run_commands=False
        )
        self.assertIn("G3-HEX", self.codes(result))

    def test_gate3_component_filter_limits_static_scan(self) -> None:
        source = self.components_dir / "src" / "components" / "UiButton" / "UiButton.vue"
        _write(source, source.read_text(encoding="utf-8").replace(
            "const base = 'rounded-md", "const accent = '#ff0000';\nconst base = 'rounded-md"
        ))

        result = validate_gate_3(
            self.spec_dir,
            self.components_dir,
            self.root,
            "standard",
            run_commands=False,
            component_filter={"UiCard"},
        )
        self.assertNotIn("G3-HEX", self.codes(result))

    def test_gate3_rejects_deep_and_important(self) -> None:
        source = self.components_dir / "src" / "components" / "UiCard" / "UiCard.vue"
        _write(source, source.read_text(encoding="utf-8").replace(
            "</template>",
            "\n<style scoped>\n.card :deep(.inner) { color: red !important; }\n</style>\n</template>",
        ))

        result = validate_gate_3(
            self.spec_dir, self.components_dir, self.root, "standard", run_commands=False
        )
        codes = self.codes(result)
        self.assertIn("G3-DEEP", codes)
        self.assertIn("G3-IMPORTANT", codes)

    def test_gate3_rejects_two_segment_cn(self) -> None:
        source = self.components_dir / "src" / "components" / "UiCard" / "UiCard.vue"
        _write(source, source.read_text(encoding="utf-8").replace(
            "cn(base, attrs.class as string | undefined, protectedStates)",
            "cn(base, attrs.class as string | undefined)",
        ))

        result = validate_gate_3(
            self.spec_dir, self.components_dir, self.root, "standard", run_commands=False
        )
        self.assertIn("G3-CN-SEGMENTS", self.codes(result))

    def test_gate3_cn_nested_call_not_miscounted(self) -> None:
        source = self.components_dir / "src" / "components" / "UiCard" / "UiCard.vue"
        _write(source, source.read_text(encoding="utf-8").replace(
            "cn(base, attrs.class as string | undefined, protectedStates)",
            "cn(clsx(base, 'px-2'), attrs.class as string | undefined)",
        ))

        result = validate_gate_3(
            self.spec_dir, self.components_dir, self.root, "standard", run_commands=False
        )
        self.assertIn("G3-CN-SEGMENTS", self.codes(result))

    def test_gate4_rejects_deprecated_component_still_visible(self) -> None:
        index_path = self.components_dir / "ui-index.md"
        _write(index_path, index_path.read_text(encoding="utf-8") + "| UiBadge | L1 | deprecated | x | y |\n")

        result = validate_gate_4(self.spec_dir, self.components_dir)
        self.assertIn("G4-DEPRECATED-VISIBLE", self.codes(result))

    def test_gate4_accepts_clean_library(self) -> None:
        result = validate_gate_4(self.spec_dir, self.components_dir)
        self.assertFalse(result.errors, [finding.message for finding in result.errors])

    def test_gate4_rejects_overdue_exception(self) -> None:
        _write(
            self.components_dir / "exceptions.md",
            EXCEPTIONS_MD.replace("2099-12-31", "2020-01-01"),
        )

        result = validate_gate_4(self.spec_dir, self.components_dir)
        self.assertIn("G4-EXCEPTION-OVERDUE", self.codes(result))

    def test_gate4_rejects_missing_blind_first_take(self) -> None:
        (self.spec_dir / "review-notes" / "2026-01-01-first-take.json").unlink()

        result = validate_gate_4(self.spec_dir, self.components_dir)
        self.assertIn("G4-BLIND-FIRST-TAKE", self.codes(result))

    def test_gate4_rejects_open_blocking_finding(self) -> None:
        path = self.spec_dir / "review-notes" / "2026-01-02-trace.json"
        payload = self.read_json(path)
        payload["findings"][0]["status"] = "open"
        payload["blocking"] = 1
        self.write_json(path, payload)

        result = validate_gate_4(self.spec_dir, self.components_dir)
        self.assertIn("G4-CONFIRMER-OPEN", self.codes(result))

    def test_gate5_rejects_missing_board_row(self) -> None:
        _write(
            self.root / "ASSETS.md",
            "| asset | summary | path |\n| --- | --- | --- |\n"
            "| ui-spec | Design constitution | `ui-system/spec/` |\n",
        )

        result = validate_gate_5(self.root, self.spec_dir, self.components_dir)
        self.assertIn("G5-BOARD-ROW", self.codes(result))

    def test_gate5_accepts_complete_project(self) -> None:
        result = validate_gate_5(self.root, self.spec_dir, self.components_dir)
        self.assertFalse(result.errors, [finding.message for finding in result.errors])


# ---------------------------------------------------------------------------
# 2. deterministic token compilation
# ---------------------------------------------------------------------------


class TokenCompilerTests(FixtureTestCase):
    """DTCG parsing, alias cycles, tier behaviour and zero drift."""

    def test_compile_is_deterministic(self) -> None:
        first, errors = build_outputs(self.spec_dir, "standard")
        second, errors2 = build_outputs(self.spec_dir, "standard")
        self.assertEqual(errors, [])
        self.assertEqual(errors2, [])
        self.assertEqual(first, second)

    def test_check_detects_compilation_drift(self) -> None:
        path = self.spec_dir / "tokens" / "semantic.light.tokens.json"
        tokens = self.read_json(path)
        tokens["bg"]["surface"]["$value"] = "{color.slate.50}"
        self.write_json(path, tokens)

        errors, _warnings = check_outputs(self.spec_dir, "standard")
        self.assertTrue(errors)
        self.assertTrue(any("漂移" in error for error in errors))

    def test_check_passes_without_drift(self) -> None:
        errors, _warnings = check_outputs(self.spec_dir, "standard")
        self.assertEqual(errors, [])

    def test_standard_clears_default_palette(self) -> None:
        outputs, _errors = build_outputs(self.spec_dir, "standard")
        self.assertIn("--color-*: initial;", outputs["tailwind-theme.css"])

    def test_mvb_keeps_default_palette(self) -> None:
        outputs, _errors = build_outputs(self.spec_dir, "mvb")
        self.assertNotIn("--color-*: initial;", outputs["tailwind-theme.css"])

    def test_scale_clears_default_palette(self) -> None:
        outputs, _errors = build_outputs(self.spec_dir, "scale")
        self.assertIn("--color-*: initial;", outputs["tailwind-theme.css"])

    def test_css_contains_multi_dimension_blocks(self) -> None:
        outputs, _errors = build_outputs(self.spec_dir, "standard")
        css = outputs["tokens.css"]
        self.assertIn(":root {", css)
        self.assertIn('[data-theme="dark"]', css)
        self.assertIn('[data-density="compact"]', css)
        self.assertIn('[data-intensity="expressive"]', css)
        self.assertIn('[data-brand="acme"]', css)
        self.assertIn("--ui-bg-canvas", css)
        self.assertNotIn("--ui-primitive-", css)

    def test_gate1_covers_the_brand_matrix(self) -> None:
        result = validate_gate_1(self.spec_dir, "standard")
        self.assertFalse(result.errors, [finding.message for finding in result.errors])

    def test_declared_dark_theme_requires_token_file(self) -> None:
        (self.spec_dir / "tokens" / "semantic.dark.tokens.json").unlink()
        result = validate_gate_1(self.spec_dir, "standard")
        self.assertIn("G1-MISSING-THEME", self.codes(result))

    def test_brand_override_breaks_contrast_is_caught(self) -> None:
        path = self.spec_dir / "tokens" / "brands" / "acme.tokens.json"
        brand = self.read_json(path)
        brand["accent"]["primary"]["fg"]["$value"] = "{color.slate.700}"
        self.write_json(path, brand)

        result = validate_gate_1(self.spec_dir, "standard")
        messages = " ".join(finding.message for finding in result.errors)
        self.assertIn("G1-CONTRAST", {finding.code for finding in result.errors})
        self.assertIn("brand=acme", messages)

    def test_alias_cycle_is_reported(self) -> None:
        path = self.spec_dir / "tokens" / "component.tokens.json"
        self.write_json(
            path,
            {
                "table": {
                    "header": {
                        "bg": {"$type": "color", "$value": "{table.footer.bg}"},
                        "fg": {"$type": "color", "$value": "{table.header.bg}"},
                    },
                    "footer": {"bg": {"$type": "color", "$value": "{table.header.bg}"}},
                }
            },
        )
        universe = load_universe(self.spec_dir)
        self.assertTrue(any("引用环" in error for error in universe.errors))

    def test_unregistered_literal_colour_is_rejected(self) -> None:
        path = self.spec_dir / "tokens" / "semantic.light.tokens.json"
        tokens = self.read_json(path)
        tokens["bg"]["canvas"]["$value"] = "#123456"
        self.write_json(path, tokens)

        result = validate_gate_1(self.spec_dir, "standard")
        self.assertIn("G1-UNREGISTERED-COLOR", self.codes(result))

    def test_cli_check_mode_fails_on_drift(self) -> None:
        path = self.spec_dir / "tokens" / "semantic.light.tokens.json"
        tokens = self.read_json(path)
        tokens["bg"]["canvas"]["$value"] = "{color.slate.100}"
        self.write_json(path, tokens)

        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "token_compiler.py"),
                "--spec-dir",
                str(self.spec_dir),
                "--tier",
                "standard",
                "--check",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("漂移", proc.stderr)

    def test_cli_compile_writes_outputs(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "token_compiler.py"),
                "--spec-dir",
                str(self.spec_dir),
                "--tier",
                "standard",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((self.spec_dir / "dist" / "tokens" / "tokens.ts").is_file())


# ---------------------------------------------------------------------------
# 3. registry generation and retrieval
# ---------------------------------------------------------------------------


class RegistryTests(FixtureTestCase):
    """registry.json / ui-index.md generation, drift detection and retrieval."""

    def test_generated_artefacts_exist(self) -> None:
        self.assertTrue((self.components_dir / "registry.json").is_file())
        self.assertTrue((self.components_dir / "ui-index.md").is_file())

    def test_check_library_detects_drift(self) -> None:
        path = self.components_dir / "ui-index.md"
        _write(path, path.read_text(encoding="utf-8") + "\n<!-- hand edited -->\n")

        errors, _warnings = check_library(self.components_dir)
        self.assertTrue(any("漂移" in error for error in errors))

    def test_check_library_passes_on_clean_tree(self) -> None:
        errors, _warnings = check_library(self.components_dir)
        self.assertEqual(errors, [])

    def test_registry_extracts_props_and_slots(self) -> None:
        registry, errors = load_registry(self.components_dir / "registry.json")
        self.assertEqual(errors, [])
        button, message = get_component(registry, "UiButton")
        self.assertIsNotNone(button, message)
        names = [prop["name"] for prop in button["props"]]
        self.assertEqual(names, ["variant", "size", "disabled", "loading", "intensity"])
        self.assertEqual(button["slots"], ["default", "icon"])
        self.assertEqual(button["emits"], ["click"])
        self.assertTrue(button["use_when"])
        self.assertTrue(button["rules"])

    def test_deprecated_component_is_hidden_from_search(self) -> None:
        registry, _errors = load_registry(self.components_dir / "registry.json")
        hits = search(registry, "UiBadge", None, 10)
        self.assertEqual([item["name"] for item in hits], [])

    def test_deprecated_component_is_hidden_from_get(self) -> None:
        registry, _errors = load_registry(self.components_dir / "registry.json")
        component, message = get_component(registry, "UiBadge")
        self.assertIsNone(component)
        self.assertIn("deprecated", message)

    def test_deprecated_component_absent_from_index(self) -> None:
        index = (self.components_dir / "ui-index.md").read_text(encoding="utf-8")
        self.assertNotIn("UiBadge", index)

    def test_ui_search_cli_returns_top_matches(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "ui_search.py"),
                "--registry",
                str(self.components_dir / "registry.json"),
                "--query",
                "按钮",
                "--limit",
                "2",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("UiButton", proc.stdout)

    def test_ui_get_cli_prints_contract(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "ui_get.py"),
                "--registry",
                str(self.components_dir / "registry.json"),
                "--name",
                "UiButton",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("@useWhen", proc.stdout)
        self.assertIn("variant", proc.stdout)

    def test_ui_get_cli_hides_deprecated(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "ui_get.py"),
                "--registry",
                str(self.components_dir / "registry.json"),
                "--name",
                "UiBadge",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)

    @unittest.skipUnless(NODE_AVAILABLE, "node is not available")
    def test_node_generator_matches_python_generator(self) -> None:
        library = extract_library(self.components_dir)
        proc = subprocess.run(
            [
                "node",
                str(SCRIPTS_DIR / "generate_ui_registry.mjs"),
                "--components-dir",
                str(self.components_dir),
                "--check",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        expected_registry = render_registry(library.components, library.recipes)
        expected_index = render_index(library.components, library.recipes)
        self.assertEqual(
            (self.components_dir / "registry.json").read_text(encoding="utf-8"), expected_registry
        )
        self.assertEqual(
            (self.components_dir / "ui-index.md").read_text(encoding="utf-8"), expected_index
        )

    @unittest.skipUnless(NODE_AVAILABLE, "node is not available")
    def test_node_generator_detects_drift(self) -> None:
        path = self.components_dir / "registry.json"
        _write(path, "{}\n")
        proc = subprocess.run(
            [
                "node",
                str(SCRIPTS_DIR / "generate_ui_registry.mjs"),
                "--components-dir",
                str(self.components_dir),
                "--check",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("漂移", proc.stderr)


# ---------------------------------------------------------------------------
# 4. AST usage census
# ---------------------------------------------------------------------------


class UsageScanTests(FixtureTestCase):
    """The census must be AST based, staging aware and history aware."""

    def test_scan_counts_real_references_only(self) -> None:
        snapshot = build_snapshot(self.components_dir, self.root)
        by_name = {item["name"]: item for item in snapshot["components"]}
        self.assertIn("UiButton", by_name)
        self.assertIn("src/views/ListPage.vue", by_name["UiButton"]["files"])
        for excluded in (
            "src/components/UiButton.stories.ts",
            "src/components/UiButton.test.ts",
            "src/showcase/ShowcasePage.vue",
        ):
            self.assertNotIn(excluded, by_name["UiButton"]["files"])

    def test_scan_reports_staging_partition(self) -> None:
        snapshot = build_snapshot(self.components_dir, self.root)
        staged = [item["file"] for item in snapshot["staging"]]
        self.assertIn("src/views/StagingPage.vue", staged)

    def test_scan_reports_prop_variant_distribution(self) -> None:
        snapshot = build_snapshot(self.components_dir, self.root)
        by_name = {item["name"]: item for item in snapshot["components"]}
        variants = by_name["UiButton"]["prop_variants"]
        self.assertEqual(variants.get("variant=primary"), 1)
        self.assertEqual(variants.get("size=md"), 1)

    def test_scan_reports_wild_alternatives(self) -> None:
        snapshot = build_snapshot(self.components_dir, self.root)
        names = [item["name"] for item in snapshot["wild_alternatives"]]
        self.assertIn("LocalTable", names)

    def test_scan_flags_zero_reference_series_over_60_days(self) -> None:
        old_date = (_dt.date.today() - _dt.timedelta(days=70)).isoformat()
        _write_json(
            self.root / "reports" / f"usage-snapshot-{old_date}.json",
            {
                "schema_version": "1.0",
                "generated_at": old_date,
                "components": [{"name": "UiBadge", "references": 0}],
            },
        )

        snapshot = build_snapshot(self.components_dir, self.root)
        by_name = {item["name"]: item for item in snapshot["components"]}
        badge = by_name["UiBadge"]
        self.assertEqual(badge["references"], 0)
        self.assertGreaterEqual(badge["zero_days"] or 0, 60)
        self.assertTrue(badge["retire_candidate"])
        self.assertEqual(badge["verdict"], "zombie")

    def test_scan_ignores_its_own_snapshot_as_history(self) -> None:
        out = self.root / "reports" / "usage-snapshot.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        snapshot = build_snapshot(
            self.components_dir, self.root, exclude_paths=[out]
        )
        _write_json(out, snapshot)
        again = build_snapshot(self.components_dir, self.root, exclude_paths=[out])
        self.assertEqual(again["history_snapshots"], [])

    def test_scan_cli_writes_snapshot(self) -> None:
        out = self.root / "reports" / "usage-snapshot.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "scan_ui_usage.py"),
                "--components-dir",
                str(self.components_dir),
                "--consumer-root",
                str(self.root),
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(payload["staging"])

    @unittest.skipUnless(NODE_AVAILABLE, "node is not available")
    def test_node_scanner_matches_python_scanner(self) -> None:
        out = self.root / "reports" / "usage-node.json"
        proc = subprocess.run(
            [
                "node",
                str(SCRIPTS_DIR / "scan_ui_usage.mjs"),
                "--components-dir",
                str(self.components_dir),
                "--consumer-root",
                str(self.root),
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        node_payload = json.loads(out.read_text(encoding="utf-8"))
        python_payload = build_snapshot(self.components_dir, self.root)
        self.assertEqual(
            [item["name"] for item in node_payload["components"]],
            [item["name"] for item in python_payload["components"]],
        )
        self.assertEqual(
            sorted(item["file"] for item in node_payload["staging"]),
            sorted(item["file"] for item in python_payload["staging"]),
        )
        self.assertEqual(
            sorted(item["name"] for item in node_payload["wild_alternatives"]),
            sorted(item["name"] for item in python_payload["wild_alternatives"]),
        )


# ---------------------------------------------------------------------------
# 5. asset board idempotency
# ---------------------------------------------------------------------------


class AssetBoardTests(unittest.TestCase):
    """Registering the same asset twice must not duplicate the row."""

    @unittest.skipUnless(ASSET_BOARD.is_file(), "scripts/asset_board.py is not available")
    def test_register_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ui-assets-") as tmp:
            root = Path(tmp)
            (root / "ui-system" / "spec").mkdir(parents=True)
            (root / "ui-system" / "spec" / "README.md").write_text("x", encoding="utf-8")
            (root / "ui-system" / "components").mkdir(parents=True)
            (root / "ui-system" / "components" / "index.ts").write_text("x", encoding="utf-8")
            for _ in range(2):
                for asset, path in (
                    ("ui-spec", "ui-system/spec"),
                    ("component-library", "ui-system/components"),
                ):
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(ASSET_BOARD),
                            "register",
                            "--project-root",
                            str(root),
                            "--asset",
                            asset,
                            "--summary",
                            f"summary for {asset}",
                            "--path",
                            path,
                        ],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr)
            board = (root / "ASSETS.md").read_text(encoding="utf-8")
            self.assertEqual(board.count("| ui-spec |"), 1)
            self.assertEqual(board.count("| component-library |"), 1)


# ---------------------------------------------------------------------------
# 6. consumer side ratchet
# ---------------------------------------------------------------------------


class ConsumerDiffTests(FixtureTestCase):
    """Only the .vue files touched by this diff may be checked."""

    def setUp(self) -> None:
        super().setUp()
        git_init(self.root)

    def test_clean_diff_passes(self) -> None:
        result = validate_consumer_diff(self.root, "HEAD")
        self.assertFalse(result.failed, [item.message for item in result.violations])

    def test_default_palette_class_is_rejected(self) -> None:
        path = self.root / "src" / "views" / "ListPage.vue"
        _write(path, path.read_text(encoding="utf-8").replace(
            'class="local-table"', 'class="bg-blue-500"'
        ))
        _write(
            self.root / "src" / "views" / "Palette.vue",
            "<template><div class=\"bg-blue-500\">色板</div></template>\n",
        )
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-PALETTE", codes)
        self.assertTrue(result.failed)

    def test_bare_hex_is_rejected(self) -> None:
        _write(
            self.root / "src" / "views" / "Hex.vue",
            "<template><div style=\"color: #ff0000\">裸色</div></template>\n",
        )
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-HEX", codes)

    def test_deep_and_important_are_rejected(self) -> None:
        _write(
            self.root / "src" / "views" / "Deep.vue",
            "<template><div class=\"a\" /></template>\n<style scoped>\n.a :deep(.b) { color: red !important; }\n</style>\n",
        )
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-DEEP", codes)
        self.assertIn("CD-IMPORTANT", codes)

    def test_headless_import_is_reported_without_crashing(self) -> None:
        _write(
            self.root / "src" / "views" / "Headless.vue",
            "<script setup lang=\"ts\">\nimport { Dialog } from 'reka-ui'\n</script>\n<template><Dialog /></template>\n",
        )
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-DEPENDENCY", codes)
        self.assertTrue(any("reka-ui" in item.message for item in result.violations))

    def test_legacy_page_marker_is_rejected(self) -> None:
        _write(
            self.root / "src" / "views" / "Legacy.vue",
            "<!-- @ui-legacy: 历史遗留，禁止作为新页面参考范本 -->\n<template><div /></template>\n",
        )
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-LEGACY", codes)

    def test_copy_of_legacy_page_is_rejected(self) -> None:
        legacy = (
            "<!-- @ui-legacy: 历史遗留，禁止作为新页面参考范本 -->\n"
            "<template>\n"
            "  <div class=\"legacy-page\">\n"
            "    <span>历史页面内容</span>\n"
            "    <span>历史页面内容</span>\n"
            "    <span>历史页面内容</span>\n"
            "  </div>\n"
            "</template>\n"
        )
        _write(self.root / "src" / "views" / "Legacy.vue", legacy)
        _write(self.root / "src" / "views" / "Copy.vue", legacy.replace("@ui-legacy", "copied"))
        result = validate_consumer_diff(self.root, "HEAD")
        codes = {item.code for item in result.violations}
        self.assertIn("CD-LEGACY-COPY", codes)

    def test_unchanged_legacy_page_is_not_checked(self) -> None:
        legacy = (
            "<!-- @ui-legacy: 历史遗留，禁止作为新页面参考范本 -->\n"
            "<template><div>历史</div></template>\n"
        )
        _write(self.root / "src" / "views" / "Legacy.vue", legacy)
        subprocess.run(["git", "add", "-A"], cwd=str(self.root), check=True)
        subprocess.run(
            ["git", "commit", "-qm", "legacy baseline"], cwd=str(self.root), check=True
        )
        result = validate_consumer_diff(self.root, "HEAD")
        self.assertNotIn(
            "CD-LEGACY", {item.code for item in result.violations}
        )


# ---------------------------------------------------------------------------
# 7. json schema helper
# ---------------------------------------------------------------------------


class JsonSchemaTests(unittest.TestCase):
    """The bundled schema validator must support the keywords we rely on."""

    def test_required_and_nested_types(self) -> None:
        schema = {
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string", "minLength": 1},
                "count": {"type": "integer", "minimum": 0},
            },
        }
        errors = validate_instance({"count": -1}, schema)
        self.assertTrue(errors)

    def test_any_of_and_ref(self) -> None:
        schema = {
            "$defs": {"id": {"type": "string"}},
            "type": "object",
            "properties": {
                "value": {"anyOf": [{"type": "string"}, {"$ref": "#/$defs/id"}]},
            },
        }
        self.assertEqual(validate_instance({"value": "x"}, schema), [])
        self.assertTrue(validate_instance({"value": 1}, schema))

    def test_additional_properties(self) -> None:
        schema = {"type": "object", "additionalProperties": False}
        self.assertTrue(validate_instance({"x": 1}, schema))
        self.assertEqual(validate_instance({}, schema), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
