<script setup lang="ts">
import { ref, onMounted, h } from 'vue'
import { useRouter } from 'vue-router'
import {
  NCard, NSpace, NInput, NSelect, NButton, NDataTable, NTag, NPopconfirm, useMessage,
} from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { api, type MetricConfig } from '../api'
import MetricForm from './MetricForm.vue'
import { measureLabel } from '../labels'

const router = useRouter()
const message = useMessage()

const loading = ref(false)
const data = ref<MetricConfig[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const keyword = ref('')
const enabledFilter = ref<string | null>(null)
const showForm = ref(false)
const editingMetric = ref<MetricConfig | null>(null)

const enabledOptions: any[] = [
  { label: '全部', value: null },
  { label: '启用', value: 'true' },
  { label: '停用', value: 'false' },
]

async function loadData() {
  loading.value = true
  try {
    const res = await api.listMetrics({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined,
      enabled: enabledFilter.value === null ? undefined : enabledFilter.value === 'true',
    })
    data.value = res.items
    total.value = res.total
  } catch (e: any) {
    message.error(e.message)
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  loadData()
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

function handleCreate() {
  editingMetric.value = null
  showForm.value = true
}

function handleEdit(row: MetricConfig) {
  editingMetric.value = row
  showForm.value = true
}

async function handleToggleStatus(row: MetricConfig) {
  try {
    await api.setMetricStatus(row.id, !row.enabled)
    message.success(row.enabled ? '已停用' : '已启用')
    loadData()
  } catch (e: any) {
    message.error(e.message)
  }
}

async function handleDelete(row: MetricConfig) {
  try {
    await api.deleteMetric(row.id)
    message.success('已删除')
    loadData()
  } catch (e: any) {
    message.error(e.message)
  }
}

// 指标配置里的「执行」走异步：创建后台查询任务，结果到任务列表查看
// （执行查询页的即席查询仍是同步，保持不变）
async function handleRun(row: MetricConfig) {
  if (!row.enabled) {
    message.warning('指标已停用，无法执行')
    return
  }
  try {
    const task = await api.createTask({ metric_config_id: row.id, task_type: 'query' })
    message.success(`已提交任务 #${task.id}，执行结果请到任务列表查看`)
    router.push('/tasks')
  } catch (e: any) {
    message.error(e.message)
  }
}

function handleFormSuccess() {
  showForm.value = false
  loadData()
}

const columns: DataTableColumns<MetricConfig> = [
  { title: '名称', key: 'name', ellipsis: { tooltip: true } },
  { title: '描述', key: 'description', ellipsis: { tooltip: true }, width: 200 },
  {
    title: '度量', key: 'measures', width: 220, ellipsis: { tooltip: true },
    render: (row) =>
      (row.measures || []).map((m) => measureLabel(m.aggregation, m.field)).join('、') || '—',
  },
  {
    title: '状态', key: 'enabled', width: 80,
    render: (row) =>
      h(NTag, { size: 'small', type: row.enabled ? 'success' : 'default' }, { default: () => (row.enabled ? '启用' : '停用') }),
  },
  {
    title: '操作', key: 'actions', width: 260,
    render: (row) =>
      h(NSpace, { size: 'small' }, {
        default: () => [
          h(NButton, { text: true, type: 'primary', onClick: () => handleRun(row) }, { default: () => '异步执行' }),
          h(NButton, { text: true, type: 'primary', onClick: () => handleEdit(row) }, { default: () => '编辑' }),
          h(NButton, { text: true, type: row.enabled ? 'warning' : 'success', onClick: () => handleToggleStatus(row) },
            { default: () => (row.enabled ? '停用' : '启用') }),
          h(NPopconfirm, { onPositiveClick: () => handleDelete(row) }, {
            trigger: () => h(NButton, { text: true, type: 'error' }, { default: () => '删除' }),
            default: () => '确认删除该指标？',
          }),
        ],
      }),
  },
]

onMounted(loadData)
</script>

<template>
  <NCard title="指标配置">
    <NSpace justify="space-between" style="margin-bottom: 16px">
      <NSpace>
        <NInput v-model:value="keyword" placeholder="搜索指标名称" clearable style="width: 240px" @keyup.enter="handleSearch" />
        <NSelect v-model:value="enabledFilter" :options="enabledOptions" placeholder="状态" style="width: 110px" @update:value="handleSearch" />
      </NSpace>
      <NButton type="primary" @click="handleCreate">+ 新增指标</NButton>
    </NSpace>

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
      :row-key="(row: MetricConfig) => row.id"
      striped
    />

    <MetricForm
      v-if="showForm"
      :metric="editingMetric"
      @close="showForm = false"
      @success="handleFormSuccess"
    />
  </NCard>
</template>
