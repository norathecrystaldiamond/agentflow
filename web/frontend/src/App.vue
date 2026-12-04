<template>
  <el-container>
    <el-header v-if="showNav" style="display: flex; align-items: center; justify-content: space-between">
      <div style="display: flex; align-items: center; gap: 16px">
        <strong>播客工厂</strong>
        <el-menu :default-active="route.path" mode="horizontal" router style="border-bottom: none">
          <el-menu-item index="/topics">话题库</el-menu-item>
          <el-menu-item index="/studio">选题工作台</el-menu-item>
        </el-menu>
      </div>
      <el-button size="small" @click="logout">退出</el-button>
    </el-header>
    <el-main><router-view /></el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from './api'

const route = useRoute()
const router = useRouter()
const showNav = computed(() => route.path !== '/login')

async function logout() {
  await api.post('/auth/logout')
  router.push('/login')
}
</script>
