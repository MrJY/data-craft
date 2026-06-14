<script setup lang="ts">
import { ref, onMounted, onUnmounted, h } from 'vue'
import {
  NCard, NDataTable, NTag, NButton, NTabs, NTabPane, useMessage,
} from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { api, type QueryTask } from '../api'
import { columnLabel } from '../labels'

const taskTypeLabels: Record<string, string> = {
  query: '查询',
  export: '导出',
  ai_sql: 'AI SQL',
}

const message = useMessage()
const loading = ref(false)
const data = ref<QueryTask[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const statusFilter = ref('')
// 任务只存 metric_config_id，这里维护一份指标 id→名称映射，「指标名称」列据此展示
const metricNames = ref<Record<number, string>>({})
const expandedRowKeys = ref<number[]>([])
let pollTimer: any = null

const statusMeta: Record<string, { type: 'default' | 'info' | 'success' | 'error' | 'warning'; label: string }> = {
  pending: { type: 'default', label: '等待中' },
  running: { type: 'info', label: '运行中' },
  success: { type: 'success', label: '成功' },
  failed: { type: 'error', label: '失败' },
}

async function loadData() {
  loading.value = true
  try {
    const res = await api.listTasks({
      page: page.value,
      page_size: pageSize.value,
      status: statusFilter.value || undefined,
    })
    data.value = res.items
    total.value = res.total
  } catch (e: any) {
    message.error(e.message)
  } finally {
    loading.value = false
  }
}

function handlePageChange(p: number) {
  page.value = p
  loadData()
}

function handlePageSizeChange(size: number) {
  pageSize.value = size
  page.value = 1
  loadData()
}

// 拉指标列表建立 id→名称映射（名称仅为展示增强，失败时回退到「指标 N」）
async function loadMetricNames() {
  try {
    const res = await api.listMetrics({ page_size: 100 })
    metricNames.value = Object.fromEntries(res.items.map((m) => [m.id, m.name]))
  } catch {
    // ignore
  }
}

function handleStatusFilter(val: string) {
  statusFilter.value = val
  page.value = 1
  loadData()
}

async function handleRetry(row: QueryTask) {
  try {
    await api.retryTask(row.id)
    message.success('已重试')
    loadData()
  } catch (e: any) {
    message.error(e.message)
  }
}

function formatTime(t: string | null) {
  if (!t) return '—'
  return new Date(t).toLocaleString('zh-CN')
}

function renderExpandContent(row: QueryTask) {
  if (row.status === 'success' && row.result) {
    const { columns, rows, total_rows } = row.result
    const cellStyle = 'padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;text-align:left'
    return h('div', { style: 'padding:12px;background:#f8f9fa;border-radius:6px' }, [
      h('div', { style: 'font-weight:600;margin-bottom:8px' }, '查询结果'),
      h('div', { style: 'max-height:300px;overflow:auto' }, [
        h('table', { style: 'width:100%;border-collapse:collapse;background:#fff;border-radius:6px;overflow:hidden' }, [
          h('thead', {}, [
            h('tr', {}, columns.map((c) =>
              h('th', { style: cellStyle + ';background:#f1f3f5;font-weight:600' }, columnLabel(c)))),
          ]),
          h('tbody', {}, rows.map((r) =>
            h('tr', {}, r.map((cell) => h('td', { style: cellStyle }, String(cell)))))),
        ]),
      ]),
      h('div', { style: 'margin-top:8px;color:#999;font-size:12px' }, `共 ${total_rows} 行`),
    ])
  }
  if (row.error_message) {
    return h('div', { style: 'padding:12px;background:#fff5f5;border-radius:6px' }, [
      h('div', { style: 'font-weight:600;margin-bottom:8px;color:#e03131' }, '错误信息'),
      h('pre', { style: 'font-size:12px;color:#e03131;margin:0' }, row.error_message),
    ])
  }
  return h('div', { style: 'padding:12px;color:#999' }, '暂无结果')
}

const columns: DataTableColumns<QueryTask> = [
  { type: 'expand', renderExpand: (row) => renderExpandContent(row) },
  { title: 'ID', key: 'id', width: 60 },
  {
    title: '任务名称', key: 'metric_config_id', width: 180, ellipsis: { tooltip: true },
    render: (row) =>
      row.metric_config_id
        ? (metricNames.value[row.metric_config_id] ?? `指标 ${row.metric_config_id}`)
        : (row.task_name || 'AI执行'),
  },
  {
    title: '类型', key: 'task_type', width: 80,
    render: (row) => h(NTag, { size: 'small', bordered: false }, { default: () => taskTypeLabels[row.task_type] || row.task_type }),
  },
  {
    title: '状态', key: 'status', width: 90,
    render: (row) => {
      const s = statusMeta[row.status] || { type: 'default' as const, label: row.status }
      return h(NTag, { size: 'small', type: s.type, bordered: false }, { default: () => s.label })
    },
  },
  { title: '重试', key: 'retry', width: 70, render: (row) => `${row.retry_count}/${row.max_retries}` },
  { title: '创建时间', key: 'created_at', width: 170, render: (row) => formatTime(row.created_at) },
  { title: '完成时间', key: 'finished_at', width: 170, render: (row) => formatTime(row.finished_at) },
  {
    title: '操作', key: 'actions', width: 90,
    render: (row) =>
      row.status === 'failed'
        ? h(NButton, { text: true, type: 'warning', onClick: () => handleRetry(row) }, { default: () => '重试' })
        : h('span', { style: 'color:#ccc' }, '—'),
  },
]

function startPoll() {
  stopPoll()
  pollTimer = setInterval(() => {
    const hasActive = data.value.some((t) => t.status === 'pending' || t.status === 'running')
    if (hasActive) loadData()
  }, 5000)
}
function stopPoll() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

onMounted(() => {
  loadMetricNames()
  loadData()
  startPoll()
})
onUnmounted(stopPoll)
</script>

<template>
  <NCard title="任务列表">
    <NTabs type="line" :value="statusFilter" @update:value="handleStatusFilter" style="margin-bottom: 16px">
      <NTabPane name="" tab="全部" />
      <NTabPane name="pending" tab="等待中" />
      <NTabPane name="running" tab="运行中" />
      <NTabPane name="success" tab="成功" />
      <NTabPane name="failed" tab="失败" />
    </NTabs>

    <NDataTable
      remote
      :columns="columns"
      :data="data"
      :loading="loading"
      :pagination="{
        page,
        pageSize,
        itemCount: total,
        pageSizes: [10, 20, 50, 100],
        showSizePicker: true,
        prefix: ({ itemCount }: { itemCount?: number }) => `共 ${itemCount ?? 0} 条`,
        onChange: handlePageChange,
        onUpdatePageSize: handlePageSizeChange,
      }"
      :row-key="(row: QueryTask) => row.id"
      :expanded-row-keys="expandedRowKeys"
      @update:expanded-row-keys="(keys: any) => (expandedRowKeys = keys as number[])"
      striped
    />
  </NCard>
</template>
