<template>
  <div>
    <el-card style="margin-bottom: 12px" header="生成初稿">
      <el-form label-width="90px">
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="话题标题">
              <el-input v-model="form.topic_title" placeholder="话题标题（可从话题库复制）" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="垂类">
              <el-select v-model="form.profile" placeholder="选择垂类预设">
                <el-option v-for="c in categories" :key="c.code" :label="`${c.name}（${c.code}）`" :value="c.code" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="slug">
              <el-input v-model="form.slug" placeholder="选题短名，如 paigu" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="话题正文">
          <el-input v-model="form.topic_text" type="textarea" :rows="4"
                    placeholder="话题素材/背景（可从话题库复制，也可手填）" />
        </el-form-item>
        <el-button type="primary" :loading="generating" @click="generate">生成初稿</el-button>
      </el-form>
    </el-card>

    <el-alert v-if="generating" type="info" :closable="false" style="margin-bottom: 12px"
              title="生成中……逐字稿 3000+ 字需要几分钟，页面每 3 秒自动查询状态" />
    <el-alert v-if="failedMessage" type="error" :closable="false" style="margin-bottom: 12px"
              :title="`生成失败：${failedMessage}`" />

    <template v-if="detail && detail.draft">
      <el-card style="margin-bottom: 12px">
        <template #header>
          <span>{{ detail.draft.title || detail.slug }}（{{ detail.profile }} · {{ detail.status }}）</span>
        </template>
        <p style="margin-top: 0"><strong>Hook：</strong>{{ detail.draft.hook }}</p>
        <p v-if="detail.message" style="color: #909399"><strong>生成备注：</strong>{{ detail.message }}</p>
        <div v-if="todoLines.length" style="margin-bottom: 8px">
          <strong>todo_list（待人工确认）：</strong>
          <ul style="margin: 4px 0; padding-left: 20px">
            <li v-for="(t, i) in todoLines" :key="i" style="color: #b45309">{{ t }}</li>
          </ul>
        </div>
        <strong>正文（在线改稿）：</strong>
        <el-input v-model="editedMain" type="textarea" :rows="18" style="margin-top: 6px" />
        <div style="margin-top: 8px">
          <el-button type="primary" :loading="saving" @click="saveDraft">保存改稿</el-button>
          <el-button :loading="exporting" @click="exportJson">导出 JSON</el-button>
        </div>
        <el-alert v-if="exportedPath" type="success" :closable="false" style="margin-top: 8px"
                  :title="`已落盘：${exportedPath}`" />
      </el-card>

      <el-card v-if="validation" header="校验面板">
        <el-tag :type="rangeTagType" style="margin-right: 8px">
          纯正文 {{ validation.pure_char_count }} 字{{ rangeText }}
        </el-tag>
        <el-tag :type="validation.over_25_sentences.count ? 'danger' : 'success'" style="margin-right: 8px">
          超25字句 {{ validation.over_25_sentences.count }} 句
        </el-tag>
        <el-tag :type="validation.anchor_match ? 'success' : 'danger'" style="margin-right: 8px">
          锚点↔素材 {{ validation.anchor_match ? '一一对应' : '不对应' }}（{{ validation.anchors.length }}/{{ validation.media_timestamps.length }}）
        </el-tag>
        <el-tag :type="validation.sources_valid && validation.sources_count ? 'success' : 'danger'">
          来源 {{ validation.sources_count }} 条{{ validation.sources_valid ? '' : '（缺链接或日期）' }}
        </el-tag>
        <div v-if="validation.over_25_sentences.examples.length" style="margin-top: 8px; color: #909399">
          <div v-for="(s, i) in validation.over_25_sentences.examples" :key="i">例句：{{ s }}</div>
        </div>
      </el-card>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const categories = [
  { code: 'girlstalk', name: '闺蜜闲聊' },
  { code: 'career', name: '硬核职场' },
  { code: 'entertainment', name: '娱乐八卦' },
  { code: 'finance', name: '财经深度' },
  { code: 'tech', name: '科技前沿' },
  { code: 'sports', name: '体育热血' },
  { code: 'politics', name: '政治深度' },
  { code: 'mystery', name: '悬疑案件' },
]

const form = reactive({ topic_title: '', profile: '', slug: '', topic_text: '' })
const generating = ref(false)
const failedMessage = ref('')
const detail = ref(null)
const editedMain = ref('')
const validation = ref(null)
const saving = ref(false)
const exporting = ref(false)
const exportedPath = ref('')
let pollTimer = null

const todoLines = computed(() => (detail.value?.draft?.todo_list || []).filter(Boolean))
const rangeText = computed(() => {
  const r = validation.value?.word_range
  return r ? ` / 区间 ${r[0]}-${r[1]}` : ''
})
const rangeTagType = computed(() => {
  const inRange = validation.value?.in_range
  if (inRange === null || inRange === undefined) return 'info'
  return inRange ? 'success' : 'danger'
})

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

async function generate() {
  if (!form.topic_title.trim()) { ElMessage.warning('请填话题标题'); return }
  if (!form.profile) { ElMessage.warning('请选垂类'); return }
  if (!form.slug.trim()) { ElMessage.warning('请填 slug'); return }
  generating.value = true
  failedMessage.value = ''
  detail.value = null
  validation.value = null
  exportedPath.value = ''
  try {
    const { data } = await api.post('/studio/generate', { ...form })
    startPolling(data.slug)
  } catch (e) {
    generating.value = false
    ElMessage.error(e.response?.data?.detail || '生成触发失败')
  }
}

function startPolling(slug) {
  stopPolling()
  pollTimer = setInterval(async () => {
    try {
      const { data } = await api.get(`/studio/episodes/${slug}`)
      if (data.status === 'ok') {
        stopPolling()
        generating.value = false
        loadDetail(data)
        ElMessage.success('初稿已生成')
      } else if (data.status === 'failed') {
        stopPolling()
        generating.value = false
        failedMessage.value = data.message || '未知原因'
      }
    } catch { /* 轮询失败继续等下一轮 */ }
  }, 3000)
}

function loadDetail(data) {
  detail.value = data
  editedMain.value = data.draft?.main_content || ''
  validation.value = data.validation
}

async function saveDraft() {
  if (!detail.value?.draft) return
  saving.value = true
  try {
    const draft = { ...detail.value.draft, main_content: editedMain.value }
    const { data } = await api.put(`/studio/episodes/${detail.value.slug}`, { draft })
    loadDetail(data)
    ElMessage.success('改稿已保存，校验面板已刷新')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function exportJson() {
  if (!detail.value?.draft) return
  exporting.value = true
  try {
    const { data } = await api.post(`/studio/episodes/${detail.value.slug}/export`)
    exportedPath.value = data.path
    ElMessage.success('已导出 JSON（仅落本地文件，不对外发布）')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '导出失败')
  } finally {
    exporting.value = false
  }
}

onBeforeUnmount(stopPolling)
</script>
