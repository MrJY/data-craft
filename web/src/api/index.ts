import axios from 'axios'
import type { AxiosResponse } from 'axios'

const http = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

// 响应解包：后端 {"code":0,"data":...} → 返回 data
http.interceptors.response.use(
  (res: AxiosResponse) => {
    const body = res.data
    if (body && body.code === 0) {
      return body.data
    }
    const err = new Error(body?.message || '请求失败')
    return Promise.reject(err)
  },
  (error) => {
    const msg = error.response?.data?.message || error.message || '网络错误'
    return Promise.reject(new Error(msg))
  },
)

// ---------- 类型 ----------
export interface FilterItem {
  field: string
  op: string
  value: any
}

export interface OrderItem {
  field: string
  dir: 'asc' | 'desc'
}

export interface MeasureItem {
  aggregation: string
  field: string | null
}

export interface MetricConfig {
  id: number
  name: string
  description: string | null
  source_dataset: string
  measures: MeasureItem[]
  dimensions: string[]
  filters: FilterItem[]
  order_by: OrderItem[]
  enabled: boolean
}

export interface MetricPayload {
  name: string
  description?: string | null
  source_dataset?: string
  measures?: MeasureItem[]
  dimensions?: string[]
  filters?: FilterItem[]
  order_by?: OrderItem[]
}

export interface ListResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface RunResult {
  columns: string[]
  rows: any[][]
  total_rows: number
}

export interface QueryTask {
  id: number
  task_type: string
  metric_config_id: number | null
  task_name: string | null
  status: string
  result: RunResult | null
  error_message: string | null
  retry_count: number
  max_retries: number
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface AiChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AiChatResult {
  action: 'ask' | 'reject' | 'submit'
  message: string
  task: QueryTask | null
}

// ---------- API ----------
export const api = {
  listMetrics(params?: { enabled?: boolean; keyword?: string; page?: number; page_size?: number }) {
    return http.get<any, ListResult<MetricConfig>>('/metrics', { params })
  },
  createMetric(data: MetricPayload) {
    return http.post<any, MetricConfig>('/metrics', data)
  },
  updateMetric(id: number, data: MetricPayload) {
    return http.put<any, MetricConfig>(`/metrics/${id}`, data)
  },
  setMetricStatus(id: number, enabled: boolean) {
    return http.patch<any, MetricConfig>(`/metrics/${id}/status`, { enabled })
  },
  deleteMetric(id: number) {
    return http.delete(`/metrics/${id}`)
  },
  runMetric(id: number, extraFilters?: FilterItem[]) {
    return http.post<any, RunResult>(`/metrics/${id}/run`, { extra_filters: extraFilters || [] })
  },
  createTask(data: { metric_config_id: number; task_type?: string; params?: any }) {
    return http.post<any, QueryTask>('/tasks', data)
  },
  listTasks(params?: { status?: string; metric_config_id?: number; page?: number; page_size?: number }) {
    return http.get<any, ListResult<QueryTask>>('/tasks', { params })
  },
  getTask(id: number) {
    return http.get<any, QueryTask>(`/tasks/${id}`)
  },
  retryTask(id: number) {
    return http.post<any, QueryTask>(`/tasks/${id}/retry`)
  },
  getFacets(dataset = 'assets') {
    return http.get<any, Record<string, string[]>>(`/datasets/${dataset}/facets`)
  },
  getAiMcpManifest() {
    return http.get<any, any>('/ai/mcp')
  },
  submitAiSqlTask(data: { requirement: string; sql: string }) {
    return http.post<any, QueryTask>('/ai/mcp/submit-sql-query-task', data)
  },
  aiChat(data: { messages: AiChatMessage[] }) {
    return http.post<any, AiChatResult>('/ai/chat', data)
  },
}
