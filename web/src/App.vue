<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NConfigProvider, NLayout, NLayoutHeader, NMessageProvider, NTab, NTabs, dateZhCN, zhCN } from 'naive-ui'

const route = useRoute()
const router = useRouter()

const tabValue = computed(() => route.path)

function handleTabChange(path: string) {
  router.push(path)
}

const tabs = [
  { path: '/', label: '指标配置' },
  { path: '/run', label: '执行查询' },
  { path: '/ai', label: 'AI执行' },
  { path: '/tasks', label: '任务列表' },
]
</script>

<template>
  <NConfigProvider :locale="zhCN" :date-locale="dateZhCN">
    <NMessageProvider>
      <NLayout style="height: 100vh; display: flex; flex-direction: column;">
        <NLayoutHeader bordered style="padding: 0 24px; display: flex; align-items: center; height: 56px; flex-shrink: 0;">
          <div style="font-size: 18px; font-weight: 700; color: #4c6ef5; margin-right: 32px; white-space: nowrap;">
            📊 DataCraft
          </div>
          <NTabs :value="tabValue" type="line" @update:value="handleTabChange" style="flex: 1;">
            <NTab v-for="tab in tabs" :key="tab.path" :name="tab.path">
              {{ tab.label }}
            </NTab>
          </NTabs>
        </NLayoutHeader>
        <div class="page-body">
          <div class="page-content">
            <router-view />
          </div>
        </div>
      </NLayout>
    </NMessageProvider>
  </NConfigProvider>
</template>

<style>
html,
body,
#app {
  height: 100%;
  margin: 0;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: #f8f9fa;
}

/* 内容区占满剩余高度，超出时内部滚动，整页高度固定为视口高度不随内容增长 */
.page-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.page-content {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  width: 100%;
  box-sizing: border-box;
}
</style>
