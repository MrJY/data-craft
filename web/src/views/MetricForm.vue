<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import {
  NModal, NCard, NForm, NFormItem, NInput, NSelect, NButton, NSpace, useMessage,
} from 'naive-ui'
import type { FormInst, FormRules } from 'naive-ui'
import { api, type MetricConfig, type MetricPayload } from '../api'
import FilterValueInput from '../components/FilterValueInput.vue'
import {
  fieldLabel, columnLabel, measureKey, toOptions, opOptionsFor,
  FIELD_OPS, FIELD_LABELS, AGG_LABELS, normalizeFilterValue,
} from '../labels'

const facets = ref<Record<string, string[]>>({})

const props = defineProps<{
  metric: MetricConfig | null
}>()

const emit = defineEmits<{
  close: []
  success: []
}>()

const message = useMessage()
const formRef = ref<FormInst | null>(null)
const saving = ref(false)

// count(*) 在字段下拉里的哨兵值（不能用 null，否则 NSelect 视为「未选择」无法选中）；提交后端时转回 null
const COUNT_ALL = '*'

const form = ref<MetricPayload>({
  name: '',
  description: '',
  source_dataset: 'assets',
  measures: [{ aggregation: 'count', field: COUNT_ALL }],
  dimensions: [],
  filters: [],
  order_by: [],
})

const rules: FormRules = {
  name: { required: true, message: '请输入名称', trigger: 'blur' },
}

const aggOptions = toOptions(['count', 'sum', 'avg', 'max', 'min'], AGG_LABELS)

const dimensionOptions = ['status', 'uploader', 'city', 'platform', 'tags'].map((x) => ({
  label: fieldLabel(x),
  value: x,
}))

// 某度量的统计字段下拉：
// - count 只需「总记录数」(count(*))；count(数值字段) 在本表恒等于 count(*)，无意义
// - sum/avg/max/min 只能选数值字段
function measureFieldOptions(agg: string) {
  return agg === 'count'
    ? [{ label: '总记录数', value: COUNT_ALL }]
    : [
        { label: fieldLabel('file_size_bytes'), value: 'file_size_bytes' },
        { label: fieldLabel('duration_seconds'), value: 'duration_seconds' },
      ]
}

// 切换某度量的聚合方式时修正其统计字段，避免残留非法值
function onMeasureAggChange(m: { aggregation: string; field: string | null }) {
  if (m.aggregation === 'count') {
    m.field = COUNT_ALL
  } else if (!m.field || m.field === COUNT_ALL) {
    m.field = null // 强制用户重新选择数值字段
  }
}

function addMeasure() {
  form.value.measures = [...(form.value.measures || []), { aggregation: 'count', field: COUNT_ALL }]
}
function removeMeasure(index: number) {
  const list = [...(form.value.measures || [])]
  list.splice(index, 1)
  form.value.measures = list
}

const filterFieldOptions = toOptions(
  ['status', 'uploader', 'city', 'platform', 'file_size_bytes', 'duration_seconds', 'uploaded_at', 'tags'],
  FIELD_LABELS,
)
// 切换筛选字段：清空操作符（若不再支持）和值（值控件类型会变）
function onFilterFieldChange(f: { field: string; op: string; value: any }) {
  const allowed = FIELD_OPS[f.field] || []
  if (!allowed.includes(f.op)) f.op = ''
  f.value = null
}

// 切换操作符：清空值（单值/多选/区间的 shape 不同）
function onFilterOpChange(f: { op: string; value: any }) {
  f.value = null
}

// 可排序列 = 当前分组维度 + 各度量列（度量 key）
const sortableFields = computed(() => [
  ...(form.value.dimensions || []),
  ...(form.value.measures || []).map((m) => measureKey(m.aggregation, m.field === COUNT_ALL ? null : m.field)),
])

// 每行的字段下拉：排除其它行已选的列，避免同一列被重复排序
function orderByOptions(rowIndex: number) {
  const usedByOthers = new Set(
    (form.value.order_by || []).filter((_, i) => i !== rowIndex).map((o) => o.field),
  )
  return sortableFields.value
    .filter((f) => !usedByOthers.has(f))
    .map((f) => ({ label: columnLabel(f), value: f }))
}

// 所有可排序列都已用完时禁止再加
const canAddOrderBy = computed(
  () => (form.value.order_by || []).length < sortableFields.value.length,
)

function addFilter() {
  form.value.filters = [...(form.value.filters || []), { field: '', op: '', value: null }]
}
function removeFilter(index: number) {
  const list = [...(form.value.filters || [])]
  list.splice(index, 1)
  form.value.filters = list
}
function addOrderBy() {
  // 默认选第一个尚未被使用的列，避免新增即重复
  const used = new Set((form.value.order_by || []).map((o) => o.field))
  const next = sortableFields.value.find((f) => !used.has(f))
  if (!next) return
  form.value.order_by = [...(form.value.order_by || []), { field: next, dir: 'desc' }]
}
function removeOrderBy(index: number) {
  const list = [...(form.value.order_by || [])]
  list.splice(index, 1)
  form.value.order_by = list
}

onMounted(() => {
  if (props.metric) {
    form.value = {
      name: props.metric.name,
      description: props.metric.description,
      source_dataset: props.metric.source_dataset,
      // 后端 count 的 field=null 表示 count(*)，映射成哨兵值以便下拉正常回显
      measures: props.metric.measures.map((m) => ({
        aggregation: m.aggregation,
        field: m.aggregation === 'count' && m.field === null ? COUNT_ALL : m.field,
      })),
      dimensions: [...props.metric.dimensions],
      filters: props.metric.filters.map((f) => ({ ...f })),
      order_by: props.metric.order_by.map((o) => ({ ...o })),
    }
  }
  api.getFacets().then((f) => { facets.value = f }).catch(() => {})
})

async function handleSave() {
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  const measures = form.value.measures || []
  if (!measures.length) {
    message.warning('至少添加一个度量')
    return
  }
  if (measures.some((m) => m.aggregation !== 'count' && (!m.field || m.field === COUNT_ALL))) {
    message.warning('非计数度量必须选择数值统计字段')
    return
  }
  saving.value = true
  try {
    const sortable = new Set(sortableFields.value)
    const payload: MetricPayload = {
      ...form.value,
      // 哨兵值 '*'(总记录数) 转回 null，对应后端 count(*)
      measures: measures.map((m) => ({
        aggregation: m.aggregation,
        field: m.field === COUNT_ALL ? null : m.field,
      })),
      filters: (form.value.filters || []).map((f) => ({
        ...f,
        value: normalizeFilterValue(f.op, f.value),
      })),
      // 丢弃指向已删除度量/维度的排序项
      order_by: (form.value.order_by || []).filter((o) => sortable.has(o.field)),
    }
    if (props.metric) {
      await api.updateMetric(props.metric.id, payload)
      message.success('更新成功')
    } else {
      await api.createMetric(payload)
      message.success('创建成功')
    }
    emit('success')
  } catch (e: any) {
    message.error(e.message)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <NModal :show="true" :mask-closable="false" style="width: 860px; max-width: 92vw">
    <NCard :title="metric ? '编辑指标' : '新增指标'" :bordered="false" size="small">
      <NForm ref="formRef" :model="form" :rules="rules" label-placement="left" :label-width="90">
        <NFormItem label="名称" path="name">
          <NInput v-model:value="form.name" placeholder="指标名称" />
        </NFormItem>
        <NFormItem label="描述">
          <NInput v-model:value="form.description" type="textarea" :rows="2" placeholder="可选" />
        </NFormItem>
        <NFormItem label="度量">
          <div style="width: 100%">
            <div v-for="(m, i) in form.measures" :key="i" style="display: flex; gap: 8px; margin-bottom: 8px">
              <NSelect v-model:value="m.aggregation" :options="aggOptions" style="flex: 1" @update:value="() => onMeasureAggChange(m)" />
              <NSelect v-model:value="m.field" :options="measureFieldOptions(m.aggregation)" placeholder="统计字段" style="flex: 1" />
              <NButton text type="error" @click="removeMeasure(i)">✕</NButton>
            </div>
            <NButton dashed block @click="addMeasure">+ 添加度量</NButton>
          </div>
        </NFormItem>
        <NFormItem label="分组维度">
          <NSelect v-model:value="form.dimensions" :options="dimensionOptions" multiple />
        </NFormItem>
        <NFormItem label="筛选条件">
          <div style="width: 100%">
            <div v-for="(f, i) in form.filters" :key="i" style="display: flex; gap: 8px; margin-bottom: 8px">
              <NSelect v-model:value="f.field" :options="filterFieldOptions" placeholder="字段" style="flex: 2" @update:value="() => onFilterFieldChange(f)" />
              <NSelect v-model:value="f.op" :options="opOptionsFor(f.field)" placeholder="操作" style="flex: 1" @update:value="() => onFilterOpChange(f)" />
              <FilterValueInput :field="f.field" :op="f.op" :facets="facets" v-model="f.value" />
              <NButton text type="error" @click="removeFilter(i)">✕</NButton>
            </div>
            <NButton dashed block @click="addFilter">+ 添加筛选</NButton>
          </div>
        </NFormItem>
        <NFormItem label="排序">
          <div style="width: 100%">
            <div v-for="(o, i) in form.order_by" :key="i" style="display: flex; gap: 8px; margin-bottom: 8px">
              <NSelect v-model:value="o.field" :options="orderByOptions(i)" placeholder="排序列" style="flex: 1" />
              <NSelect v-model:value="o.dir" :options="[{ label: '升序', value: 'asc' }, { label: '降序', value: 'desc' }]" style="width: 100px" />
              <NButton text type="error" @click="removeOrderBy(i)">✕</NButton>
            </div>
            <NButton dashed block :disabled="!canAddOrderBy" @click="addOrderBy">+ 添加排序</NButton>
          </div>
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="emit('close')">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleSave">保存</NButton>
        </NSpace>
      </template>
    </NCard>
  </NModal>
</template>
