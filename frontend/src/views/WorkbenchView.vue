<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
        <button v-if="showHeritageChainButton" class="btn accent" data-testid="heritage-chain" type="button" @click="loadHeritageChain">
          传承链追溯
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="(field, index) in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="index < 3" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 学徒培养：已结课工序与可续学班次筛选 -->
    <aside v-if="meta.key === 'apprentice'" class="heritage-panel continuation-panel" data-testid="continuation-filter-panel">
      <div class="panel-head">
        <h3>续学班次筛选</h3>
        <button class="link" type="button" @click="showContinuationPanel = !showContinuationPanel">
          {{ showContinuationPanel ? '收起' : '展开' }}
        </button>
      </div>
      <template v-if="showContinuationPanel">
        <div class="filter-bar">
          <label class="filter-item">
            <span>学徒</span>
            <select v-model.number="continuationApprenticeId" data-testid="continuation-apprentice">
              <option v-for="row in rows" :key="row.id" :value="Number(row.id)">
                {{ row['学徒姓名'] }}（{{ row['原班次名称'] || '未关联原班次' }}）
              </option>
            </select>
          </label>
          <label class="filter-item">
            <span>已结课工序</span>
            <select v-model="continuationProcess" data-testid="continuation-process">
              <option value="">全部已结课工序</option>
              <option v-for="name in progress?.已结课工序 ?? []" :key="name" :value="name">{{ name }}</option>
            </select>
          </label>
          <button class="btn" data-testid="continuation-query" type="button" @click="loadCandidates">
            筛可续学班次
          </button>
        </div>

        <div v-if="progress" class="chain-display" data-testid="continuation-progress">
          <div class="chain-section">
            <span class="chain-type-badge" data-type="apprentice">{{ progress.学徒姓名 }}</span>
            <span class="chain-label">
              已结课工序：{{ progress.已结课工序.length ? progress.已结课工序.join('、') : '无' }}
            </span>
          </div>
          <div v-for="item in progress.工序" :key="item.id" class="chain-section" data-testid="continuation-process-row">
            <span class="chain-type-badge">{{ item.工序 }}</span>
            <span class="chain-label">{{ item.考核结论 }} · {{ item.考核状态 }}</span>
            <span class="chain-status" :data-status="item.可免修 ? '已确认' : '待确认'">
              {{ item.可免修 ? '计入免修' : '不计入免修' }}
            </span>
            <span class="chain-hint">{{ item.说明 }}</span>
          </div>
        </div>

        <div v-if="candidates" class="chain-display" data-testid="continuation-candidates">
          <div class="chain-section">
            <span class="chain-label">可直报名的课程</span>
          </div>
          <div v-for="course in candidates.直接报名" :key="course.班次ID" class="chain-section">
            <span class="chain-type-badge" data-type="skill_card">{{ course.班次名称 }}</span>
            <span class="chain-label">
              {{ course.传习所名称 }} · 匹配工序 {{ course.匹配工序.join('、') }} ·
              正式剩余 {{ course.席位.正式剩余 }}
            </span>
            <button class="link" data-testid="direct-enroll" type="button" @click="quickEnroll(course, null)">
              直接报名
            </button>
          </div>
          <div v-if="!candidates.直接报名.length" class="empty-state">暂无可直接报名的课程</div>

          <div class="chain-section">
            <span class="chain-label">跨所续学凭据（交给开课方兑取）</span>
          </div>
          <div v-for="item in candidates.续学凭据" :key="item.凭据ID" class="chain-section">
            <span class="chain-type-badge" data-type="creation_work">{{ item.凭据编号 }}</span>
            <span class="chain-label">
              {{ item.班次名称 }} · 可兑工序 {{ item.可兑工序.join('、') }} ·
              正式剩余 {{ item.席位.正式剩余 }} / 候补剩余 {{ item.席位.候补剩余 }}
            </span>
            <span v-if="item.免修提示" class="chain-hint">{{ item.免修提示 }}</span>
            <button
              v-if="item.可兑取"
              class="link"
              data-testid="credential-enroll"
              type="button"
              @click="quickEnroll(item, item.凭据ID)"
            >
              用凭据报名
            </button>
            <span v-else class="chain-hint error-text">{{ item.不可兑原因 }}</span>
          </div>
          <div v-if="!candidates.续学凭据.length" class="empty-state">暂无可兑取的续学凭据</div>

          <div v-for="item in candidates.未开放" :key="`skip-${item.班次ID}-${item.凭据编号 || ''}`" class="chain-section">
            <span class="chain-type-badge">{{ item.班次名称 }}</span>
            <span class="chain-hint">{{ item.原因 }}</span>
          </div>
        </div>
        <p v-if="continuationMessage" :class="continuationError ? 'error-text' : 'cross-ref-info'" data-testid="continuation-message">
          {{ continuationMessage }}
        </p>
      </template>
    </aside>

    <!-- 培训方案：凭据兑取、免修登记、成绩更正与班次取消 -->
    <aside v-if="meta.key === 'training_plan'" class="heritage-panel continuation-panel" data-testid="training-plan-panel">
      <div class="panel-head">
        <h3>续学席位与免修登记</h3>
        <button class="link" type="button" @click="showTrainingPanel = !showTrainingPanel">
          {{ showTrainingPanel ? '收起' : '展开' }}
        </button>
      </div>
      <template v-if="showTrainingPanel">
        <div class="filter-bar">
          <label class="filter-item">
            <span>学徒</span>
            <select v-model.number="continuationApprenticeId" data-testid="plan-apprentice">
              <option v-for="row in apprenticeOptions" :key="row.id" :value="Number(row.id)">
                {{ row['学徒姓名'] }}
              </option>
            </select>
          </label>
          <label class="filter-item">
            <span>班次</span>
            <select v-model.number="planClassId" data-testid="plan-class">
              <option v-for="row in rows" :key="row.id" :value="Number(row.id)">
                {{ row['课程名称'] }}（{{ row['传习所名称'] || '未关联传习所' }}）
              </option>
            </select>
          </label>
          <button class="btn" data-testid="plan-query" type="button" @click="loadPlanPanel">
            刷新席位与报名
          </button>
        </div>

        <div v-if="planSeats" class="chain-section" data-testid="plan-seats">
          <span class="chain-type-badge" data-type="skill_card">{{ planSeats.班次名称 }}</span>
          <span class="chain-label">
            正式 {{ planSeats.已占席位 }}/{{ planSeats.席位总数 }}（剩余 {{ planSeats.正式剩余 }}） ·
            候补 {{ planSeats.候补已占 }}/{{ planSeats.候补上限 }}（剩余 {{ planSeats.候补剩余 }}）
          </span>
          <span class="chain-status" :data-status="planSeats.班次状态 === '已取消' ? '已撤回' : '已确认'">
            {{ planSeats.班次状态 }}
          </span>
          <button
            v-if="planSeats.班次状态 !== '已取消'"
            class="link"
            data-testid="cancel-class"
            type="button"
            @click="cancelSelectedClass"
          >
            取消本班
          </button>
        </div>

        <div class="chain-display" data-testid="plan-enrollments">
          <div v-for="entry in planEnrollments" :key="entry.id" class="chain-section">
            <span class="chain-type-badge" data-type="apprentice">{{ entry.学徒姓名 }}</span>
            <span class="chain-label">
              {{ entry.报名方式 }}{{ entry.凭据编号 ? ` · ${entry.凭据编号}` : '' }} ·
              {{ entry.状态 }}{{ entry.席位类型 ? ` / ${entry.席位类型}席位` : '' }} ·
              免修 {{ entry.免修状态 }}
              <template v-if="entry.免修工序?.length">（{{ entry.免修工序.join('、') }}）</template>
            </span>
            <button
              v-if="entry.状态 === '受理中'"
              class="link"
              data-testid="confirm-enrollment"
              type="button"
              @click="confirmSelectedEnrollment(entry)"
            >
              确认报名
            </button>
            <button
              v-if="entry.状态 === '已确认'"
              class="link"
              data-testid="apply-exemption"
              type="button"
              @click="applySelectedExemption(entry)"
            >
              登记免修
            </button>
            <button
              v-if="entry.状态 === '受理中' || entry.状态 === '已确认'"
              class="link"
              data-testid="cancel-enrollment"
              type="button"
              @click="cancelSelectedEnrollment(entry)"
            >
              {{ entry.状态 === '受理中' ? '撤回报名' : '退班' }}
            </button>
          </div>
          <div v-if="!planEnrollments.length" class="empty-state">该班次暂无报名记录</div>
        </div>

        <div class="filter-bar" data-testid="plan-enroll-form">
          <label class="filter-item">
            <span>报名学徒</span>
            <select v-model.number="continuationApprenticeId" data-testid="plan-enroll-apprentice">
              <option v-for="row in apprenticeOptions" :key="row.id" :value="Number(row.id)">
                {{ row['学徒姓名'] }}
              </option>
            </select>
          </label>
          <label class="filter-item">
            <span>续学凭据</span>
            <select v-model="planCredentialId" data-testid="plan-enroll-credential">
              <option value="">不使用凭据</option>
              <option v-for="item in planCredentials" :key="item.凭据ID" :value="String(item.凭据ID)">
                {{ item.凭据编号 }}（{{ item.班次名称 }}）
              </option>
            </select>
          </label>
          <button class="btn primary" data-testid="submit-enrollment" type="button" @click="submitPlanEnrollment">
            提交报名请求
          </button>
        </div>

        <div class="filter-bar" data-testid="score-correction-form">
          <label class="filter-item">
            <span>成绩更正工序</span>
            <select v-model="correctionProcess" data-testid="correction-process">
              <option value="">选择工序</option>
              <option v-for="name in planProcesses" :key="name" :value="name">{{ name }}</option>
            </select>
          </label>
          <label class="filter-item">
            <span>更正为</span>
            <select v-model="correctionConclusion" data-testid="correction-conclusion">
              <option value="待补考">待补考</option>
              <option value="合格">合格</option>
            </select>
          </label>
          <button class="btn" data-testid="submit-correction" type="button" @click="submitSelectedCorrection">
            提交考核更正
          </button>
        </div>
        <p v-if="continuationMessage" :class="continuationError ? 'error-text' : 'cross-ref-info'" data-testid="plan-message">
          {{ continuationMessage }}
        </p>
        <div v-if="exemptionFailure" class="chain-section" data-testid="exemption-failure">
          <span class="chain-label">
            免修申请失败：「{{ exemptionFailure.班次名称 }}」还剩正式席位 {{ exemptionFailure.正式剩余 }}，
            候补席位 {{ exemptionFailure.候补剩余 }}；可取消本班后从学徒培养的候选筛选重新报名
          </span>
          <RouterLink class="link" to="/apprentice">
            去候选筛选重新报名
          </RouterLink>
        </div>
      </template>
    </aside>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
      <span v-if="crossRefInfo" class="cross-ref-info">{{ crossRefInfo }}</span>
    </footer>

    <!-- 跨模块传承链面板 -->
    <aside v-if="showHeritagePanel" class="heritage-panel" data-testid="heritage-panel">
      <div class="panel-head">
        <h3>技艺传承链</h3>
        <button class="link" type="button" @click="showHeritagePanel = false">收起</button>
      </div>
      <div v-if="chainLoading" class="panel-loading">加载传承链中…</div>
      <div v-else-if="chainError" class="error-text">{{ chainError }}</div>
      <div v-else class="chain-display">
        <div class="chain-section" v-for="node in chainNodes" :key="node.id">
          <span class="chain-type-badge" :data-type="node.type">{{ node.type === 'craft_category' ? '门类' : node.type === 'artisan' ? '传承人' : node.type === 'apprentice' ? '学徒' : node.type === 'skill_card' ? '技艺' : node.type === 'creation_work' ? '作品' : node.type }}</span>
          <span class="chain-label">{{ node.label }}</span>
          <span v-if="node.data && node.data.status" class="chain-status" :data-status="node.data.status">{{ node.data.status }}</span>
        </div>
        <div v-if="!chainNodes.length" class="empty-state">暂无传承链数据，请先建立跨模块引用</div>
        <div class="chain-edges" v-if="chainEdges.length">
          <div class="edge-item" v-for="(edge, idx) in chainEdges" :key="idx">
            {{ edge.from }} → {{ edge.to }}: {{ edge.label }}
          </div>
        </div>
      </div>
    </aside>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  applyExemption,
  cancelClass,
  cancelEnrollment,
  confirmEnrollment,
  createEntry,
  downloadEntries,
  listEntries,
  loadApprenticeProgress,
  loadClassSeats,
  loadContinuationCandidates,
  loadEnrollments,
  moduleMeta,
  runAction as applyAction,
  submitEnrollment,
  submitScoreCorrection,
} from '@/api/backend-service'
import { fetchJson } from '@/api/client'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const route = useRoute()
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
// 学徒培养需要按已结课工序/可续学班次检索，培训方案需要按传习所和工序检索。
const FILTER_FIELDS: Record<string, string[]> = {
  apprentice: ['学徒姓名', '已结课工序', '可续学班次'],
  training_plan: ['课程名称', '传习所名称', '工序'],
}
const filterFields = FILTER_FIELDS[meta.key] ?? meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

// 跨所续学：学徒培养页筛班次，培训方案页登记免修
const showContinuationPanel = ref(true)
const showTrainingPanel = ref(true)
const continuationApprenticeId = ref(0)
const continuationProcess = ref('')
const progress = ref<any>(null)
const candidates = ref<any>(null)
const planClassId = ref(0)
const planSeats = ref<any>(null)
const planEnrollments = ref<any[]>([])
const planProcesses = ref<string[]>([])
const apprenticeOptions = ref<EntryRow[]>([])
const correctionProcess = ref('')
const correctionConclusion = ref('待补考')
const planCredentialId = ref('')
const planCredentials = ref<any[]>([])
const continuationMessage = ref('')
const continuationError = ref(false)
const exemptionFailure = ref<any>(null)

// 跨模块显示
const crossRefInfo = ref('')
const showHeritagePanel = ref(false)
const chainLoading = ref(false)
const chainError = ref('')
const chainNodes = ref<any[]>([])
const chainEdges = ref<any[]>([])

const showHeritageChainButton = computed(() =>
  ['skill_card', 'artisan'].includes(meta.key)
)
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function loadHeritageChain() {
  showHeritagePanel.value = !showHeritagePanel.value
  if (!showHeritagePanel.value) return
  chainLoading.value = true
  chainError.value = ''
  try {
    const params = new URLSearchParams()
    if (meta.key === 'skill_card' && rows.value.length > 0) {
      params.set('skill_card_id', String((rows.value[0] as any).id || 1))
    } else if (meta.key === 'artisan' && rows.value.length > 0) {
      params.set('artisan_id', String((rows.value[0] as any).id || 1))
    }
    const data = await fetchJson<any>(`/api/cross/heritage-chain?${params.toString()}`)
    const chain = data.chain || data
    chainNodes.value = chain.nodes || []
    chainEdges.value = chain.edges || []
  } catch (e: any) {
    chainError.value = e?.message || '传承链加载失败'
  } finally {
    chainLoading.value = false
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
    // 显示跨模块引用提示
    loadCrossRefInfo()
    await initContinuationPanels()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

// ── 续学面板 ────────────────────────────────────────────────────

function setContinuationMessage(message: string, failed = false) {
  continuationMessage.value = message
  continuationError.value = failed
}

async function initContinuationPanels() {
  if (meta.key === 'apprentice') {
    if (!rows.value.length) return
    if (!continuationApprenticeId.value || !rows.value.some((row) => Number(row.id) === continuationApprenticeId.value)) {
      // 默认选中已关联原班次的学徒，便于直接按已结课工序筛续学班次。
      const preferred = rows.value.find((row) => row['原班次名称']) ?? rows.value[0]
      continuationApprenticeId.value = Number(preferred.id)
    }
    if (route.query.process) {
      continuationProcess.value = String(route.query.process)
      showContinuationPanel.value = true
    }
    await loadProgressAndCandidates()
  } else if (meta.key === 'training_plan') {
    if (!rows.value.length) return
    if (!planClassId.value || !rows.value.some((row) => Number(row.id) === planClassId.value)) {
      // 默认选中带传习所和工序的班次，便于直接核对席位与免修。
      const preferred = rows.value.find((row) => row['传习所名称'] && row['工序']) ?? rows.value[0]
      planClassId.value = Number(preferred.id)
    }
    if (!apprenticeOptions.value.length) {
      const payload = await listEntries('apprentice', {})
      apprenticeOptions.value = payload.items
    }
    if (!continuationApprenticeId.value && apprenticeOptions.value.length) {
      continuationApprenticeId.value = Number(apprenticeOptions.value[0].id)
    }
    await loadPlanPanel()
  }
}

async function loadProgressAndCandidates() {
  if (!continuationApprenticeId.value) return
  try {
    progress.value = await loadApprenticeProgress(continuationApprenticeId.value)
    await loadCandidates()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '工序进度读取失败', true)
  }
}

async function loadCandidates() {
  if (!continuationApprenticeId.value) return
  try {
    candidates.value = await loadContinuationCandidates(
      continuationApprenticeId.value,
      continuationProcess.value || undefined,
    )
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '可续学班次筛选失败', true)
  }
}

async function quickEnroll(course: any, credentialId: number | null) {
  try {
    const result = await submitEnrollment({
      apprentice_id: continuationApprenticeId.value,
      class_id: Number(course.班次ID),
      credential_id: credentialId,
    })
    setContinuationMessage(result.message, !result.ok)
    await loadCandidates()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '报名请求提交失败', true)
  }
}

async function loadPlanPanel() {
  if (!planClassId.value) return
  try {
    planSeats.value = await loadClassSeats(planClassId.value)
    const ledger = await loadEnrollments({ class_id: String(planClassId.value) })
    planEnrollments.value = ledger.报名 ?? []
    const plan = rows.value.find((row) => Number(row.id) === planClassId.value)
    planProcesses.value = String(plan?.['工序'] ?? '')
      .split(/[、,，/]/)
      .map((name) => name.trim())
      .filter(Boolean)
    if (continuationApprenticeId.value) {
      const detail = await loadApprenticeProgress(continuationApprenticeId.value)
      progress.value = detail
      planProcesses.value = detail.工序.map((item: any) => item.工序)
      planCredentials.value = detail.续学凭据 ?? []
    }
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '席位与报名读取失败', true)
  }
}

async function confirmSelectedEnrollment(entry: any) {
  try {
    const result = await confirmEnrollment(Number(entry.id))
    setContinuationMessage(result.message, !result.ok)
    await loadPlanPanel()
    await reloadRowsOnly()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '确认报名失败', true)
  }
}

async function cancelSelectedEnrollment(entry: any) {
  try {
    const result = await cancelEnrollment(Number(entry.id), entry.状态 === '受理中' ? '学徒撤回报名' : '学徒退班')
    setContinuationMessage(result.message, !result.ok)
    await loadPlanPanel()
    await reloadRowsOnly()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '取消报名失败', true)
  }
}

async function applySelectedExemption(entry: any) {
  try {
    const result = await applyExemption(Number(entry.id))
    setContinuationMessage(result.message, !result.ok)
    if (!result.ok) {
      exemptionFailure.value = {
        ...(result.剩余席位 ?? result.席位 ?? {}),
        班次名称: entry.班次名称,
        失败工序: (result.免修记录?.未通过工序 ?? []).map((item: any) => item.工序).join('、'),
      }
    } else {
      exemptionFailure.value = null
    }
    await loadPlanPanel()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '免修登记失败', true)
  }
}

async function submitPlanEnrollment() {
  if (!continuationApprenticeId.value || !planClassId.value) {
    setContinuationMessage('请选择学徒和班次', true)
    return
  }
  try {
    const result = await submitEnrollment({
      apprentice_id: continuationApprenticeId.value,
      class_id: planClassId.value,
      credential_id: planCredentialId.value ? Number(planCredentialId.value) : null,
      remark: '培训方案页提交',
    })
    setContinuationMessage(result.message, !result.ok)
    await loadPlanPanel()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '报名请求提交失败', true)
  }
}

async function submitSelectedCorrection() {
  if (!correctionProcess.value || !continuationApprenticeId.value) {
    setContinuationMessage('请选择学徒和要更正的工序', true)
    return
  }
  const detail = await loadApprenticeProgress(continuationApprenticeId.value).catch(() => null)
  const processRow = detail?.工序?.find((item: any) => item.工序 === correctionProcess.value)
  const originalClassId = Number(
    processRow?.原班次ID ?? detail?.续学凭据?.[0]?.原班次ID ?? 0,
  )
  if (!originalClassId) {
    setContinuationMessage('该学徒没有可更正的原始班次考核', true)
    return
  }
  try {
    const result = await submitScoreCorrection({
      apprentice_id: continuationApprenticeId.value,
      process: correctionProcess.value,
      original_class_id: originalClassId,
      corrected_conclusion: correctionConclusion.value,
      master_name: String(processRow?.负责人 ?? ''),
    })
    setContinuationMessage(result.message, !result.ok)
    await loadPlanPanel()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '成绩更正提交失败', true)
  }
}

async function cancelSelectedClass() {
  if (!planClassId.value) return
  try {
    const result = await cancelClass(planClassId.value, '开课方取消班次')
    setContinuationMessage(result.message, !result.ok)
    await loadPlanPanel()
    await reloadRowsOnly()
  } catch (error) {
    setContinuationMessage(error instanceof Error ? error.message : '取消班次失败', true)
  }
}

async function reloadRowsOnly() {
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch {
    /* 列表刷新失败时保留当前面板内容 */
  }
}

async function loadCrossRefInfo() {
  try {
    const data = await fetchJson<any>('/api/cross/overview-refs')
    const links = data.cross_links
    if (!links) return
    const infoParts: string[] = []
    if (meta.key === 'artisan' && links.artisan_with_category !== undefined) infoParts.push(`${links.artisan_with_category} 位传承人已关联门类`)
    if (meta.key === 'apprentice' && links.apprentice_with_artisan !== undefined) infoParts.push(`${links.apprentice_with_artisan} 位学徒已关联师傅`)
    if (meta.key === 'skill_card' && links.skill_card_with_category !== undefined) infoParts.push(`${links.skill_card_with_category} 项技艺已归入门类`)
    if (meta.key === 'raw_material' && links.raw_material_with_skill !== undefined) infoParts.push(`${links.raw_material_with_skill} 批原料已关联技艺`)
    if (meta.key === 'tooling' && links.tooling_with_skill !== undefined) infoParts.push(`${links.tooling_with_skill} 件工具已关联技艺`)
    if (meta.key === 'creation_work' && links.creation_work_with_relations !== undefined) infoParts.push(`${links.creation_work_with_relations} 件作品已关联技艺和传承人`)
    if (meta.key === 'authentication' && links.authentication_with_work !== undefined) infoParts.push(`${links.authentication_with_work} 条认证已关联作品`)
    crossRefInfo.value = infoParts.length ? '跨模块引用: ' + infoParts.join('；') : ''
  } catch {
    crossRefInfo.value = ''
  }
}

onMounted(reload)
</script>
