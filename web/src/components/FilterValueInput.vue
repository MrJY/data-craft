<script setup lang="ts">
import { computed } from 'vue'
import { NInput, NInputNumber, NSelect, NDatePicker } from 'naive-ui'
import { FIELD_KIND, valueLabel } from '../labels'

const props = defineProps<{
  field: string
  op: string
  facets: Record<string, string[]>
}>()

// 筛选值，shape 随 字段类型 + 操作符 变化：
// - select 单选 → string；select 多选(in) → string[]
// - number 单值 → number；number 区间(between) → [number, number]
// - date 单值 → "yyyy-MM-dd HH:mm:ss"；date 区间(between) → [string, string]
const model = defineModel<any>()

const kind = computed(() => FIELD_KIND[props.field])
// 多选：属于(in) / 标签包含任一 / 标签包含全部
const isMulti = computed(() => ['in', 'contains_any', 'contains_all'].includes(props.op))
const isRange = computed(() => props.op === 'between')

const selectOptions = computed(() =>
  (props.facets[props.field] || []).map((v) => ({ label: valueLabel(props.field, v), value: v })),
)

// 数字区间用本地代理读写 [下界, 上界]
const low = computed({
  get: () => (Array.isArray(model.value) ? model.value[0] : null),
  set: (v) => { model.value = [v, Array.isArray(model.value) ? model.value[1] : null] },
})
const high = computed({
  get: () => (Array.isArray(model.value) ? model.value[1] : null),
  set: (v) => { model.value = [Array.isArray(model.value) ? model.value[0] : null, v] },
})
</script>

<template>
  <!-- 下拉：审核状态 / 上传人 / 城市 / 投放平台 / 标签 -->
  <NSelect
    v-if="kind === 'select'"
    v-model:value="model"
    :options="selectOptions"
    :multiple="isMulti"
    filterable
    :placeholder="isMulti ? '可多选' : '选择值'"
    style="flex: 2"
  />

  <!-- 数字：文件大小 / 视频时长 -->
  <template v-else-if="kind === 'number'">
    <template v-if="isRange">
      <NInputNumber v-model:value="low" placeholder="下界" style="flex: 1" />
      <NInputNumber v-model:value="high" placeholder="上界" style="flex: 1" />
    </template>
    <NInputNumber v-else v-model:value="model" placeholder="数值" style="flex: 2" />
  </template>

  <!-- 日期：上传时间 -->
  <NDatePicker
    v-else-if="kind === 'date'"
    v-model:formatted-value="model"
    :type="isRange ? 'datetimerange' : 'datetime'"
    value-format="yyyy-MM-dd HH:mm:ss"
    clearable
    style="flex: 2"
  />

  <!-- 兜底 -->
  <NInput v-else v-model:value="model" placeholder="值" style="flex: 2" />
</template>
