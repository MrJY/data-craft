// 字段 / 聚合 / 操作符 的中文标签集中管理，前端一律展示中文
export const FIELD_LABELS: Record<string, string> = {
  asset_id: '素材 ID',
  title: '素材标题',
  uploader: '上传人',
  uploaded_at: '上传时间',
  file_size_bytes: '文件大小',
  status: '审核状态',
  tags: '标签',
  city: '城市',
  platform: '投放平台',
  duration_seconds: '视频时长',
}

// 度量在结果列里用的中文（与「字段标签」分开，读起来更自然，如「平均文件大小」）
const MEASURE_AGG_LABELS: Record<string, string> = {
  count: '数量',
  sum: '求和',
  avg: '平均',
  max: '最大',
  min: '最小',
}

const AGG_KEYS = ['count', 'sum', 'avg', 'max', 'min']

// 度量 → 结果列 key（须与后端 query_builder.measure_key 一致）
export function measureKey(aggregation: string, field: string | null): string {
  if (aggregation === 'count' && !field) return 'count'
  return `${aggregation}_${field}`
}

// 度量 → 中文标签：count 无字段→「数量」；其余→聚合中文+字段中文（如「平均文件大小」）
export function measureLabel(aggregation: string, field: string | null): string {
  if (aggregation === 'count' && !field) return '数量'
  if (aggregation === 'count') return `${fieldLabel(field as string)}计数`
  return `${MEASURE_AGG_LABELS[aggregation] || aggregation}${fieldLabel(field as string)}`
}

// 把度量 key 解析回 {aggregation, field}
function parseMeasureKey(key: string): { aggregation: string; field: string | null } | null {
  if (key === 'count') return { aggregation: 'count', field: null }
  for (const agg of AGG_KEYS) {
    if (key.startsWith(`${agg}_`)) return { aggregation: agg, field: key.slice(agg.length + 1) }
  }
  return null
}

// 结果表头：维度列用字段标签，度量列（key 如 avg_file_size_bytes）解析成中文
export function columnLabel(key: string): string {
  if (FIELD_LABELS[key]) return FIELD_LABELS[key]
  const m = parseMeasureKey(key)
  return m ? measureLabel(m.aggregation, m.field) : key
}

export const AGG_LABELS: Record<string, string> = {
  count: '计数',
  sum: '求和',
  avg: '平均值',
  max: '最大值',
  min: '最小值',
}

export const OP_LABELS: Record<string, string> = {
  eq: '等于',
  neq: '不等于',
  in: '属于',
  gt: '大于',
  gte: '大于等于',
  lt: '小于',
  lte: '小于等于',
  between: '介于',
  contains: '包含',
  contains_any: '包含任一',
  contains_all: '包含全部',
}

// 枚举字段的「值」中文映射（值本身是英文的字段，目前仅审核状态）
export const STATUS_LABELS: Record<string, string> = {
  approved: '已通过',
  rejected: '已拒绝',
  pending: '待审核',
}

const VALUE_LABELS: Record<string, Record<string, string>> = {
  status: STATUS_LABELS,
}

// 字段值 → 显示文案；非枚举字段（城市/平台等本就是中文）原样返回
export function valueLabel(field: string, value: string): string {
  return VALUE_LABELS[field]?.[value] ?? value
}

// 各字段的值输入控件类型：select 下拉 / number 数字 / date 日期
export const FIELD_KIND: Record<string, 'select' | 'number' | 'date'> = {
  status: 'select',
  uploader: 'select',
  city: 'select',
  platform: 'select',
  tags: 'select',
  file_size_bytes: 'number',
  duration_seconds: 'number',
  uploaded_at: 'date',
}

// 各字段支持的操作符，需与后端 app/registry.py 的 ops 保持一致
export const FIELD_OPS: Record<string, string[]> = {
  status: ['eq', 'neq', 'in'],
  uploader: ['eq', 'in'],
  city: ['eq', 'in'],
  platform: ['eq', 'in'],
  file_size_bytes: ['eq', 'gt', 'gte', 'lt', 'lte'],
  duration_seconds: ['gt', 'gte', 'lt', 'lte', 'between'],
  uploaded_at: ['gte', 'lte', 'between'],
  tags: ['contains_any', 'contains_all'],
}

// 返回某字段可用的操作符下拉选项（中文）；字段未选时返回全集
export function opOptionsFor(field: string) {
  const ops = FIELD_OPS[field] || Object.keys(OP_LABELS)
  return ops.map((v) => ({ label: OP_LABELS[v] || v, value: v }))
}

// 提交前规范化筛选值：in / between 需要数组，按逗号拆分
const ARRAY_OPS = ['in', 'between', 'contains_any', 'contains_all']

export function normalizeFilterValue(op: string, raw: any): any {
  if (ARRAY_OPS.includes(op)) {
    if (Array.isArray(raw)) return raw
    return String(raw ?? '')
      .split(',')
      .map((s) => s.trim())
      .filter((s) => s !== '')
  }
  return raw
}

export function fieldLabel(name: string): string {
  return FIELD_LABELS[name] || name
}

export function aggLabel(name: string): string {
  return AGG_LABELS[name] || name
}

export function opLabel(name: string): string {
  return OP_LABELS[name] || name
}

// 下拉选项工具：value 保持英文（提交给后端），label 显示中文
export function toOptions(values: string[], labels: Record<string, string>) {
  return values.map((v) => ({ label: labels[v] || v, value: v }))
}
