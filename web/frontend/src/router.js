import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue') },
  { path: '/topics', component: () => import('./views/Topics.vue') },
  { path: '/studio', component: () => import('./views/Studio.vue') },
  { path: '/', redirect: '/topics' },
]

export default createRouter({ history: createWebHistory(), routes })
