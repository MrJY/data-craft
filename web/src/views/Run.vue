<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import {
  NCard, NSelect, NButton, NSpace, NDataTable, NSpin, NEmpty, useMessage,
} from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { api, type MetricConfig, type FilterItem, type RunResult } from '../api'
import FilterValueInput from '../components/FilterValueInput.vue'
import {
  columnLabel, valueLabel, toOptions, opOptionsFor, FIELD_OPS, FIELD_LABELS,
  normalizeFilterValue,
} from '../labels'

const route = useRoute()
const message = useMessage()

const metrics = ref<MetricConfig[]>([])
const selectedId = ref<number | null>(null)
const loading = ref(false)
const result = ref<RunResult | null>(null)
const facets = ref<Record<string, string[]>>({})

// 结果表格客户端分页：runMetric 一次返回全部行，表格本地翻页。
const pagination = reactive({
  page: 1,
  pageSize: 10,
  showSizePicker: true,
  pageSizes: [10, 20, 50, 100],
  onUpdatePage: (p: number) => { pagination.page = p },
  onUpdatePageSize: (ps: number) => { pagination.pageSize = ps; pagination.page = 1 },
})

const showExtra = ref(false)
const extraFilters = ref<FilterItem[]>([])
const filterFieldOptions = toOptions(
  ['status', 'uploader', 'city', 'platform', 'file_size_bytes', 'duration_seconds', 'uploaded_at', 'tags'],
  FIELD_LABELS,
)
function addExtraFilter() {
  extraFilters.value.push({ field: '', op: '', value: null })
}
// 切换字段：清空不兼容的操作符 + 值（值控件类型会变）
function onFilterFieldChange(f: FilterItem) {
  const allowed = FIELD_OPS[f.field] || []
  if (!allowed.includes(f.op)) f.op = ''
  f.value = null
}
// 切换操作符：清空值（单值/多选/区间 shape 不同）
function onFilterOpChange(f: FilterItem) {
  f.value = null
}
function removeExtraFilter(i: number) {
  extraFilters.value.splice(i, 1)
}

async function loadMetrics() {
  try {
    const res = await api.listMetrics({ enabled: true, page_size: 100 })
    metrics.value = res.items
    if (route.query.metricId) {
      const id = Number(route.query.metricId)
      if (res.items.some((m) => m.id === id)) {
        selectedId.value = id
        handleRun()
      }
    }
  } catch (e: any) {
    message.error(e.message)
  }
}

async function handleRun() {
  if (!selectedId.value) {
    message.warning('请先选择指标')
    return
  }
  loading.value = true
  result.value = null
  pagination.page = 1
  try {
    const valid = extraFilters.value
      .filter((f) => f.field && f.op)
      .map((f) => ({ ...f, value: normalizeFilterValue(f.op, f.value) }))
    result.value = await api.runMetric(selectedId.value, valid.length ? valid : undefined)
  } catch (e: any) {
    message.error(e.message)
  } finally {
    loading.value = false
  }
}

function buildColumns(cols: string[]): DataTableColumns {
  return cols.map((c) => ({
    title: columnLabel(c),
    key: c,
    ellipsis: { tooltip: true },
    // 枚举字段（如审核状态）的值映射成中文；其它原样
    render: (row: any) => valueLabel(c, String(row[c])),
  }))
}

function toRowObjects(res: RunResult) {
  return res.rows.map((r, i) =>
    Object.fromEntries([['_idx', i], ...res.columns.map((c, j) => [c, r[j]])]),
  )
}

onMounted(() => {
  loadMetrics()
  api.getFacets().then((f) => { facets.value = f }).catch(() => {})
})
</script>

<template>
  <NCard title="执行查询">
    <NSpace align="center" style="margin-bottom: 16px">
      <NSelect
        v-model:value="selectedId"
        :options="metrics.map((m) => ({ label: m.name, value: m.id }))"
        placeholder="选择指标"
        filterable
        style="width: 360px"
      />
      <NButton type="primary" :loading="loading" @click="handleRun">执行</NButton>
      <NButton text @click="showExtra = !showExtra">
        {{ showExtra ? '收起筛选' : '附加筛选' }}
      </NButton>
    </NSpace>

    <div v-if="showExtra" style="margin-bottom: 16px; padding: 12px; background: #f8f9fa; border-radius: 8px">
      <div v-for="(f, i) in extraFilters" :key="i" style="display: flex; gap: 8px; margin-bottom: 8px">
        <NSelect v-model:value="f.field" :options="filterFieldOptions" placeholder="字段" style="flex: 2" @update:value="() => onFilterFieldChange(f)" />
        <NSelect v-model:value="f.op" :options="opOptionsFor(f.field)" placeholder="操作" style="flex: 1" @update:value="() => onFilterOpChange(f)" />
        <FilterValueInput :field="f.field" :op="f.op" :facets="facets" v-model="f.value" />
        <NButton text type="error" @click="removeExtraFilter(i)">✕</NButton>
      </div>
      <NButton dashed size="small" @click="addExtraFilter">+ 添加筛选</NButton>
    </div>

    <NSpin :show="loading">
      <template v-if="result">
        <NDataTable
          :columns="buildColumns(result.columns)"
          :data="toRowObjects(result)"
          :row-key="(row: any) => row._idx"
          :pagination="pagination"
          striped
          style="margin-top: 16px"
        />
        <div style="margin-top: 8px; color: #999; font-size: 13px">共 {{ result.total_rows }} 行</div>
      </template>
      <NEmpty v-else description="选择指标并点击执行" style="padding: 80px 0" />
    </NSpin>
  </NCard>
</template>
