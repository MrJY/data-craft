<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  NButton, NInput, NSpace, NTag,
} from 'naive-ui'
import { api, type AiChatMessage, type QueryTask } from '../api'

type ChatAction = 'ask' | 'reject' | 'submit'

interface ChatBubble extends AiChatMessage {
  id: string
  action?: ChatAction
  task?: QueryTask | null
  analysis?: string
  typing?: boolean
  thinking?: boolean
}

const STORAGE_KEY = 'datacraft.ai.messages'
const router = useRouter()
const sending = ref(false)
const input = ref('')
const streamRef = ref<HTMLElement | null>(null)

const suggestions = [
  '统计各城市已通过素材的平均视频时长',
  '查看不同审核状态的素材数量',
  '查询张三上传素材的文件大小分布',
  '分析各投放平台已通过素材的平均时长',
]

const welcomeMessage = (): ChatBubble => ({
  id: crypto.randomUUID(),
  role: 'assistant',
  content: '直接告诉我你想查什么数据。字段不支持时我会说明原因，条件不明确时我会先追问；能执行的需求会创建后台任务，结果在任务列表查看。',
})

const messages = ref<ChatBubble[]>([welcomeMessage()])

const savedHistory = computed<AiChatMessage[]>(() =>
  messages.value
    .filter((m) => !m.thinking)
    .map((m) => ({ role: m.role, content: m.content })),
)

function persistMessages() {
  const saved = messages.value
    .filter((m) => !m.thinking)
    .map(({ id, role, content, action, task, analysis }) => ({ id, role, content, action, task, analysis }))
  localStorage.setItem(STORAGE_KEY, JSON.stringify(saved))
}

function loadMessages() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed) && parsed.length > 0) {
      messages.value = parsed.map((m) => ({
        ...m,
        id: m.id || crypto.randomUUID(),
        analysis: Array.isArray(m.analysis) ? undefined : m.analysis,
      }))
    }
  } catch {
    messages.value = [welcomeMessage()]
  }
}

watch(messages, persistMessages, { deep: true })

async function scrollToBottom() {
  await nextTick()
  if (streamRef.value) {
    streamRef.value.scrollTop = streamRef.value.scrollHeight
  }
}

function useSuggestion(text: string) {
  input.value = text
}

function newChat() {
  messages.value = [
    {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: '新的对话已开始。请描述你的数据需求。',
    },
  ]
  input.value = ''
}

function analysisFor(action: ChatAction, hasTask: boolean): string {
  if (action === 'ask') {
    return '需要补充关键信息后才能继续。'
  }
  if (action === 'reject') {
    return '当前素材数据结构不包含完成该需求所需的字段。'
  }
  return hasTask ? '需求可由现有字段完成，已提交后台查询任务。' : '需求可由现有字段完成。'
}

function addThinkingMessage() {
  const msg: ChatBubble = {
    id: crypto.randomUUID(),
    role: 'assistant',
    content: '正在分析...',
    thinking: true,
  }
  messages.value.push(msg)
  scrollToBottom()
  return msg.id
}

async function typeAssistantMessage(fullText: string, action: ChatAction, task: QueryTask | null) {
  const msg: ChatBubble = {
    id: crypto.randomUUID(),
    role: 'assistant',
    content: '',
    action,
    task,
    analysis: analysisFor(action, !!task),
    typing: true,
  }
  messages.value.push(msg)
  for (const char of fullText) {
    msg.content += char
    await new Promise((resolve) => setTimeout(resolve, 14))
    scrollToBottom()
  }
  msg.typing = false
  persistMessages()
}

async function sendMessage() {
  const content = input.value.trim()
  if (!content || sending.value) return

  const userMessage: ChatBubble = { id: crypto.randomUUID(), role: 'user', content }
  const requestHistory = [...savedHistory.value, { role: 'user' as const, content }]
  messages.value.push(userMessage)
  input.value = ''
  sending.value = true
  const thinkingId = addThinkingMessage()

  try {
    const res = await api.aiChat({
      messages: requestHistory,
    })
    messages.value = messages.value.filter((m) => m.id !== thinkingId)
    const taskText = res.task ? `\n\n已创建任务 ${res.task.id}，执行结果请到任务列表查看。` : ''
    await typeAssistantMessage(`${res.message}${taskText}`, res.action, res.task)
  } catch (e: any) {
    messages.value = messages.value.filter((m) => m.id !== thinkingId)
    await typeAssistantMessage(
      e.message || '大模型调用失败，请检查后端模型配置后重试。',
      'reject',
      null,
    )
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

function handleEnter(e: KeyboardEvent) {
  if (e.shiftKey) return
  e.preventDefault()
  sendMessage()
}

onMounted(() => {
  loadMessages()
  scrollToBottom()
})
</script>

<template>
  <div class="ai-page">
    <header class="chat-header">
      <div>
        <div class="eyebrow">DataCraft AI</div>
        <h2>AI执行</h2>
      </div>
      <NSpace align="center">
        <NTag size="small" type="info" :bordered="false">DeepSeek</NTag>
        <NButton secondary @click="newChat">新对话</NButton>
      </NSpace>
    </header>

    <main ref="streamRef" class="chat-stream">
      <div class="message-list">
        <div
          v-for="m in messages"
          :key="m.id"
          class="message-row"
          :class="m.role"
        >
          <div class="avatar">{{ m.role === 'user' ? '你' : 'AI' }}</div>
          <div class="message-main">
            <div class="message-meta">
              <span>{{ m.role === 'user' ? '你' : 'DataCraft AI' }}</span>
              <NTag v-if="m.thinking" size="small" type="info" :bordered="false">思考中</NTag>
              <NTag v-if="m.typing" size="small" type="info" :bordered="false">回复中</NTag>
              <NTag v-if="m.action === 'ask'" size="small" type="warning" :bordered="false">需确认</NTag>
              <NTag v-if="m.action === 'reject'" size="small" type="error" :bordered="false">不支持</NTag>
              <NTag v-if="m.action === 'submit'" size="small" type="success" :bordered="false">已提交</NTag>
            </div>
            <div class="message-bubble">
              <div v-if="m.analysis && !m.thinking" class="analysis-box">
                {{ m.analysis }}
              </div>
              <div class="message-content">
                {{ m.content }}<span v-if="m.typing" class="cursor" />
              </div>
              <NButton
                v-if="m.task"
                size="small"
                type="primary"
                secondary
                style="margin-top: 10px"
                @click="router.push('/tasks')"
              >
                查看任务列表
              </NButton>
            </div>
          </div>
        </div>
      </div>
    </main>

    <footer class="composer-area">
      <div class="suggestions">
        <NButton
          v-for="item in suggestions"
          :key="item"
          size="small"
          tertiary
          @click="useSuggestion(item)"
        >
          {{ item }}
        </NButton>
      </div>
      <div class="composer">
        <NInput
          v-model:value="input"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="输入你的数据需求"
          class="composer-input"
          @keydown.enter="handleEnter"
        />
        <NButton
          type="primary"
          class="send-button"
          :disabled="!input.trim()"
          :loading="sending"
          @click="sendMessage"
        >
          发送
        </NButton>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.ai-page {
  height: calc(100vh - 104px);
  min-height: 640px;
  display: flex;
  flex-direction: column;
  background: #fbfcfe;
  border: 1px solid #e8edf3;
  border-radius: 8px;
  overflow: hidden;
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 22px;
  border-bottom: 1px solid #e8edf3;
  background: rgba(255, 255, 255, 0.94);
}

.eyebrow {
  color: #667085;
  font-size: 12px;
}

.chat-header h2 {
  margin: 2px 0 0;
  font-size: 20px;
  font-weight: 700;
}

.chat-stream {
  flex: 1;
  overflow: auto;
  padding: 24px;
}

.message-list {
  width: min(860px, 100%);
  margin: 0 auto;
}

.message-row {
  display: flex;
  gap: 12px;
  margin-bottom: 22px;
}

.message-row.user {
  flex-direction: row-reverse;
}

.avatar {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #edf2ff;
  color: #3651d4;
  font-weight: 700;
  font-size: 13px;
}

.message-row.user .avatar {
  background: #e7f5ef;
  color: #117348;
}

.message-main {
  max-width: min(720px, calc(100% - 52px));
}

.message-row.user .message-main {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.message-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  color: #667085;
  font-size: 12px;
}

.message-bubble {
  padding: 13px 15px;
  border: 1px solid #e8edf3;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 8px 22px rgba(15, 23, 42, 0.04);
}

.message-row.user .message-bubble {
  background: #eef8f2;
  border-color: #d7ecdf;
}

.analysis-box {
  margin-bottom: 10px;
  padding: 8px 10px;
  background: #f6f8fb;
  border: 1px solid #edf0f4;
  border-radius: 8px;
  color: #475467;
  font-size: 12px;
  line-height: 1.6;
}

.message-content {
  white-space: pre-wrap;
  line-height: 1.75;
}

.cursor {
  display: inline-block;
  width: 7px;
  height: 1.1em;
  margin-left: 2px;
  vertical-align: -0.15em;
  background: #4c6ef5;
  animation: blink 1s steps(2, start) infinite;
}

.composer-area {
  padding: 14px 22px 18px;
  border-top: 1px solid #e8edf3;
  background: rgba(255, 255, 255, 0.96);
}

.suggestions {
  width: min(860px, 100%);
  margin: 0 auto 10px;
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding-bottom: 2px;
}

.suggestions :deep(.n-button) {
  flex: 0 0 auto;
}

.composer {
  width: min(860px, 100%);
  margin: 0 auto;
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: end;
  gap: 10px;
}

.composer-input :deep(.n-input-wrapper) {
  min-height: 58px;
}

.send-button {
  min-width: 76px;
  height: 42px;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}

@media (max-width: 720px) {
  .ai-page {
    height: calc(100vh - 88px);
    min-height: 560px;
    border-left: 0;
    border-right: 0;
  }

  .chat-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .chat-stream {
    padding: 16px;
  }

  .composer {
    grid-template-columns: 1fr;
  }

  .send-button {
    width: 100%;
  }
}
</style>
