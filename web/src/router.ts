import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'metrics',
    component: () => import('./views/Metrics.vue'),
    meta: { title: '指标配置' },
  },
  {
    path: '/run',
    name: 'run',
    component: () => import('./views/Run.vue'),
    meta: { title: '执行查询' },
  },
  {
    path: '/ai',
    name: 'ai',
    component: () => import('./views/AiRun.vue'),
    meta: { title: 'AI执行' },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: () => import('./views/Tasks.vue'),
    meta: { title: '任务列表' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
