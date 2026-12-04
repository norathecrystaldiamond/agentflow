<template>
  <div>
    <el-card style="margin-bottom: 12px">
      <el-row :gutter="8" align="middle">
        <el-col :span="6">
          <el-input v-model="filters.q" placeholder="搜索话题关键词" clearable @keyup.enter="load(1)" />
        </el-col>
        <el-col :span="4">
          <el-select v-model="filters.platform" placeholder="平台" clearable>
            <el-option v-for="p in platforms" :key="p" :label="p" :value="p" />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-date-picker
            v-model="dateRange" type="daterange" value-format="YYYY-MM-DD"
            start-placeholder="发布起" end-placeholder="发布止" />
        </el-col>
        <el-col :span="8" style="text-align: right">
          <el-button @click="load(1)">查询</el-button>
          <el-button :loading="scoring" @click="rerunScores">重跑打分</el-button>
          <el-button :loading="crawling" @click="crawlNow">立即抓取</el-button>
        </el-col>
      </el-row>
    </el-card>

    <el-table :data="items" v-loading="loading" border @row-click="openDetail">
      <el-table-column label="话题" min-width="240">
        <template #default="{ row }">
          <a :href="row.link" target="_blank" rel="noopener" @click.stop>{{ row.title }}</a>
        </template>
      </el-table-column>
      <el-table-column prop="platform" label="平台" width="100" />
      <el-table-column label="匹配分" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.score != null" :type="scoreTagType(row.score)">{{ row.score }}</el-tag>
          <el-tag v-else type="info">待打分</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="垂类" width="110">
        <template #default="{ row }">{{ row.score_category || '—' }}</template>
      </el-table-column>
      <el-table-column prop="heat" label="热度" width="130" />
      <el-table-column prop="pub_date" label="发布日期" width="110" />
      <el-table-column label="收藏" width="80">
        <template #default="{ row }">
          <el-button
            :type="row.favorited ? 'warning' : 'default'" size="small"
            @click.stop="toggleFav(row)">
            {{ row.favorited ? '已收藏' : '收藏' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer v-model="drawerVisible" title="话题详情" size="40%">
      <template v-if="current">
        <h3 style="margin-top: 0">
          <a :href="current.link" target="_blank" rel="noopener">{{ current.title }}</a>
        </h3>
        <p>
          <el-tag v-if="current.score != null" :type="scoreTagType(current.score)">
            {{ current.score_category }} · {{ current.score }} 分
          </el-tag>
          <el-tag v-else type="info">待打分</el-tag>
          <el-tag type="info" style="margin-left: 6px">{{ current.platform }}</el-tag>
          <el-tag type="info" style="margin-left: 6px">{{ current.pub_date }}</el-tag>
        </p>
        <template v-if="current.score != null">
          <p><strong>推荐角度：</strong>{{ current.angle || '—' }}</p>
          <p><strong>争议点：</strong>{{ current.controversy || '—' }}</p>
        </template>
        <p v-else-if="current.score_status === 'failed'" type="warning">
          <el-alert type="warning" :closable="false" title="打分失败，可点「重跑打分」重试" />
        </p>
        <p v-else>
          <el-alert type="info" :closable="false" title="尚未打分——可点「重跑打分」触发" />
        </p>
        <p><strong>热度：</strong>{{ current.heat || '—' }}</p>
      </template>
    </el-drawer>

    <el-pagination
      style="margin-top: 12px; justify-content: flex-end"
      layout="total, prev, pager, next"
      :total="total" :page-size="pageSize" :current-page="page"
      @current-change="load" />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const platforms = ['weibo', 'zhihu', 'douyin', 'xiaohongshu', 'douban']
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const crawling = ref(false)
const scoring = ref(false)
const dateRange = ref(null)
const filters = reactive({ q: '', platform: '' })
const drawerVisible = ref(false)
const current = ref(null)

function scoreTagType(score) {
  if (score >= 70) return 'success'
  if (score >= 40) return 'warning'
  return 'info'
}

function openDetail(row) {
  current.value = row
  drawerVisible.value = true
}

async function rerunScores() {
  scoring.value = true
  try {
    const { data } = await api.post('/scores/rerun')
    ElMessage.info(`打分已触发（待打分 ${data.pending} 条），稍后点「查询」刷新`)
  } catch {
    ElMessage.error('打分触发失败')
  } finally {
    scoring.value = false
  }
}

async function load(p = page.value) {
  loading.value = true
  try {
    const params = { page: p, page_size: pageSize }
    if (filters.q) params.q = filters.q
    if (filters.platform) params.platform = filters.platform
    if (dateRange.value && dateRange.value.length === 2) {
      params.start_date = dateRange.value[0]
      params.end_date = dateRange.value[1]
    }
    const { data } = await api.get('/topics', { params })
    items.value = data.items
    total.value = data.total
    page.value = data.page
  } finally {
    loading.value = false
  }
}

async function toggleFav(row) {
  const { data } = await api.post(`/topics/${row.id}/favorite`)
  row.favorited = data.favorited
}

async function crawlNow() {
  crawling.value = true
  try {
    const { data } = await api.post('/crawl/run')
    const brief = Object.entries(data.summary)
      .map(([p, s]) => `${p}:${s.status}(${s.count})`).join(' ')
    ElMessage.info(`抓取完成 — ${brief}`)
    load(1)
  } catch {
    ElMessage.error('抓取触发失败')
  } finally {
    crawling.value = false
  }
}

onMounted(() => load(1))
</script>
