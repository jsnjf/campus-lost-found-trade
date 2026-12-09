<template>
  <div class="lf-container trade-page">
    <header class="trade-heading"><div><h1>到期拾物转售管理</h1><p>先核实来源和处置依据，再让物品进入交易。</p></div><el-button type="primary" :loading="scanning" @click="scan">扫描到期拾物</el-button></header>
    <div class="trade-flow"><span>拾物公示</span><span>到期生成草稿</span><span>管理员审核</span><span>上架与交付</span></div>
    <el-tabs v-model="tab" @tab-change="page = 1; load()"><el-tab-pane label="商品与草稿" name="products" /><el-tab-pane label="到期待转售拾物" name="candidates" /><el-tab-pane label="归属异议" name="reviews" /></el-tabs>
    <div class="trade-toolbar">
      <el-select v-if="tab === 'products'" v-model="status" aria-label="筛选商品状态" style="width: 170px" @change="page = 1; load()"><el-option label="全部商品" value="all" /><el-option v-for="value in statuses" :key="value" :label="productLabels[value]" :value="value" /></el-select>
      <span class="lf-muted">共 {{ total }} 条记录</span><el-button :loading="loading" @click="load">刷新</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading" class="trade-list-area">
      <el-table v-if="tab === 'products'" :data="products" class="trade-table" empty-text="暂无记录，可扫描到期拾物生成草稿">
        <el-table-column label="物品" min-width="230"><template #default="{ row }"><div class="trade-table-item"><el-image :src="fullImageUrl(row.images[0])" fit="cover" /><div><strong>{{ row.title }}</strong><p class="lf-muted">商品 #{{ row.id }} / 拾物 #{{ row.source_found_id }}</p></div></div></template></el-table-column>
        <el-table-column label="状态" width="120"><template #default="{ row }"><el-tag :type="row.status === 'draft' ? 'warning' : row.status === 'on_sale' ? 'success' : 'info'">{{ productLabels[row.status] }}</el-tag></template></el-table-column>
        <el-table-column label="价格" width="100"><template #default="{ row }">{{ row.price ? '¥ ' + row.price : '待填写' }}</template></el-table-column>
        <el-table-column label="操作" width="120" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="edit(row.id)">{{ row.status === 'draft' ? '编辑与审核' : '查看管理' }}</el-button></template></el-table-column>
      </el-table>
      <el-table v-else-if="tab === 'candidates'" :data="candidates" class="trade-table" empty-text="没有已到期待处理的拾物">
        <el-table-column label="拾物" min-width="240"><template #default="{ row }"><div><strong>拾物 #{{ row.item.id }} · {{ row.item.category_name }}</strong><p class="lf-muted">{{ row.item.description }}</p></div></template></el-table-column>
        <el-table-column label="认领截止" width="170"><template #default="{ row }">{{ tradeDate(row.circulation.claim_deadline_at) }}</template></el-table-column>
        <el-table-column label="转售条件" width="220"><template #default="{ row }"><el-tag :type="row.circulation.eligible ? 'success' : 'info'">{{ row.circulation.eligible ? '可生成草稿' : '暂不可转售' }}</el-tag><p v-if="!row.circulation.eligible" class="lf-muted">原因：{{ row.circulation.reasons.map(reasonText).join('、') }}</p></template></el-table-column>
        <el-table-column label="操作" width="140" fixed="right"><template #default="{ row }"><el-button link type="primary" :disabled="busy || !canExtend(row)" @click="openDeadline(row)">延长认领期限</el-button></template></el-table-column>
      </el-table>
      <template v-else>
        <article v-for="review in reviews" :key="review.id" class="trade-row lf-card"><div><div class="trade-meta"><span>异议 #{{ review.id }} / 商品 #{{ review.product_id }}</span><el-tag>{{ reviewLabels[review.status] }}</el-tag></div><p class="trade-description">{{ review.evidence }}</p><p class="lf-muted">申请人 #{{ review.applicant_id }} · {{ review.resolution || '等待核验' }}</p></div>
          <div class="trade-actions"><el-button :disabled="busy" @click="edit(review.product_id)">查看来源</el-button><template v-if="review.status === 'pending'"><el-button :disabled="busy" @click="resolve(review, 'rejected')">驳回异议</el-button><el-button type="primary" :disabled="busy" @click="resolve(review, 'upheld')">认定归属成立</el-button></template><el-button v-if="review.status === 'upheld'" :disabled="busy" @click="resolve(review, 'return')">记录归还交接</el-button></div>
        </article><el-empty v-if="!loading && !reviews.length && !error" description="暂无归属异议" />
      </template>
    </div>
    <el-pagination v-if="total > 12" v-model:current-page="page" :page-size="12" :total="total" layout="prev, pager, next" @current-change="load" />
    <el-dialog v-model="editing" :title="selected?.status === 'draft' ? '编辑交易草稿' : '商品与来源记录'" width="760px" class="trade-dialog" :close-on-click-modal="false">
      <template v-if="selected">
        <div class="trade-source"><strong>来源拾物 #{{ selected.source_found_id }}</strong><br>公示开始：{{ tradeDate(selected.source_snapshot.publicized_at) }}<br>认领截止：{{ tradeDate(selected.source_snapshot.claim_deadline_at) }}<br>拾得者：用户 #{{ selected.source_snapshot.finder_id }}<br>原始描述：{{ selected.source_snapshot.description || '未填写' }}</div>
        <div class="trade-preview"><el-image v-for="image in selected.images" :key="image" :src="fullImageUrl(image)" :preview-src-list="selected.images.map(fullImageUrl)" fit="cover" /></div>
        <el-form ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="selected.status !== 'draft' || busy">
          <el-form-item v-if="selected.status === 'draft'" label="商品图片">
            <div class="trade-upload">
              <el-upload v-model:file-list="draftFiles" class="trade-upload-picker" multiple :auto-upload="false" :limit="9" accept="image/*" list-type="picture-card" :on-exceed="onExceedImages">
                <span class="trade-upload-plus">+</span>
              </el-upload>
              <div class="trade-upload-side">
                <el-button :loading="uploading" :disabled="!draftFiles.length || busy" @click="replaceImages">上传并替换</el-button>
                <p class="lf-muted">当前 {{ selected.images.length }} 张。选好新图后整组替换（1–9 张，不支持追加）；提交前请确认是实物照片。</p>
              </div>
            </div>
          </el-form-item>
          <el-form-item label="商品标题" prop="title"><el-input v-model="form.title" maxlength="100" /></el-form-item>
          <el-form-item label="对外商品描述" prop="description"><el-input v-model="form.description" type="textarea" :rows="3" maxlength="5000" /></el-form-item>
          <div class="trade-form-grid"><el-form-item label="售价（元）" prop="price"><el-input v-model="form.price" placeholder="例如 25.00" inputmode="decimal" /></el-form-item>
            <el-form-item label="交付负责人" prop="seller_id"><el-select v-model="form.seller_id" filterable placeholder="选择负责保管与交付的账号"><el-option v-for="user in users" :key="user.id" :value="user.id" :label="`${user.real_name || user.student_no}（${user.student_no}）`" /></el-select></el-form-item></div>
          <el-form-item label="处置依据 / 授权记录" prop="disposal_basis"><el-input v-model="form.disposal_basis" type="textarea" :rows="2" maxlength="2000" placeholder="填写实际核实的处置依据，不能仅以到期作为转售依据" /></el-form-item>
          <div v-if="selected.status === 'draft'" class="trade-confirmations"><el-checkbox v-model="custody">已核实物品仍在保管，可以安排交付</el-checkbox><el-checkbox v-model="publicContent">已核查公开图片和描述，适合对外展示</el-checkbox></div>
        </el-form>
        <p v-if="selected.review_note" class="lf-muted">处理意见：{{ selected.review_note }}</p>
      </template>
      <template #footer>
        <template v-if="selected?.status === 'draft'"><el-button :disabled="busy" @click="remove('reject')">拒绝转售</el-button><el-button :disabled="busy" @click="save(false)">保存草稿</el-button><el-button type="primary" :loading="busy" :disabled="!custody || !publicContent" @click="save(true)">保存并审核上架</el-button></template>
        <el-button v-else-if="selected && ['on_sale', 'reserved'].includes(selected.status)" type="danger" :disabled="busy" @click="remove('remove')">下架商品</el-button>
        <el-button v-else @click="editing = false">关闭</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="deadlineVisible" title="延长认领期限" width="520px" :close-on-click-modal="false">
      <template v-if="deadlineTarget">
        <p class="lf-muted">拾物 #{{ deadlineTarget.item.id }} · {{ deadlineTarget.item.category_name }}，当前截止：{{ tradeDate(deadlineTarget.circulation.claim_deadline_at) }}</p>
        <el-form label-position="top">
          <el-form-item label="新的认领截止时间" required><el-date-picker v-model="deadlineAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" placeholder="选择新的截止时间" style="width: 100%" /></el-form-item>
          <el-form-item label="延长原因" required><el-input v-model="deadlineReason" type="textarea" :rows="2" maxlength="2000" placeholder="例如：已有人提供线索，需要继续核实后再决定是否转售" /></el-form-item>
        </el-form>
        <p class="lf-muted">只能往后延长，且新时间必须在未来；每次调整都会写入审计日志。</p>
      </template>
      <template #footer><el-button :disabled="savingDeadline" @click="deadlineVisible = false">取消</el-button><el-button type="primary" :loading="savingDeadline" @click="submitDeadline">确认延长</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadRawFile, type UploadUserFile } from 'element-plus'
import { tradeApi, productLabels, reasonText, reviewLabels, tradeDate, type AdminProduct, type FoundHistory, type OwnershipReview } from '@/api/trade'
import { fullImageUrl } from '@/api/request'
import { adminApi } from '@/api/admin'
import type { AdminUserOut } from '@/types'
const statuses = ['draft', 'on_sale', 'reserved', 'sold', 'frozen', 'removed']
const tab = ref('products')
// 'all' 是「全部商品」的哨兵值：不能用空字符串——el-select 拿空串会回退到 placeholder，
// 用户看到的是一个空白框（且未配 locale 时显示英文 "Select"），无法判断当前筛的是什么。
const ALL_STATUS = 'all'
const status = ref('draft')
const page = ref(1)
const total = ref(0)
const products = ref<AdminProduct[]>([])
const candidates = ref<FoundHistory[]>([])
const reviews = ref<OwnershipReview[]>([])
const users = ref<AdminUserOut[]>([])
const selected = ref<AdminProduct | null>(null)
const editing = ref(false)
const loading = ref(false)
const scanning = ref(false)
const busy = ref(false)
const error = ref('')
const custody = ref(false)
const publicContent = ref(false)
const draftFiles = ref<UploadUserFile[]>([])
const uploading = ref(false)
const deadlineVisible = ref(false)
const deadlineTarget = ref<FoundHistory | null>(null)
const deadlineAt = ref('')
const deadlineReason = ref('')
const savingDeadline = ref(false)
const formRef = ref<FormInstance>()
const form = reactive({ title: '', description: '', price: '', seller_id: undefined as number | undefined, disposal_basis: '' })
const rules: FormRules = {
  title: [{ required: true, whitespace: true, message: '请填写标题', trigger: 'blur' }],
  description: [{ required: true, whitespace: true, message: '请填写公开描述', trigger: 'blur' }],
  price: [{ pattern: /^(?:0|[1-9]\d{0,7})(?:\.\d{1,2})?$/, message: '请输入最多两位小数的金额', trigger: 'blur' }],
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    if (tab.value === 'products') { const result = await tradeApi.adminProducts(status.value === ALL_STATUS ? '' : status.value, page.value); products.value = result.items; total.value = result.total }
    else if (tab.value === 'candidates') { const result = await tradeApi.candidates(page.value); candidates.value = result.items; total.value = result.total }
    else { const result = await tradeApi.reviews(true, page.value); reviews.value = result.items; total.value = result.total }
  } catch { error.value = '管理记录加载失败，请点击刷新重试。' }
  finally { loading.value = false }
}
async function scan() {
  scanning.value = true
  try {
    const result = await tradeApi.scan()
    ElMessage({ type: result.failed ? 'warning' : 'success', message: `扫描 ${result.scanned} 条，新增 ${result.created} 份草稿${result.failed ? `，${result.failed} 条处理失败` : ''}` })
    await load()
  } catch { error.value = '扫描未完成，请稍后重试。' }
  finally { scanning.value = false }
}
async function edit(id: number) {
  try {
    selected.value = await tradeApi.adminProduct(id)
    const product = selected.value
    Object.assign(form, { title: product.title, description: product.description, price: product.price || '', seller_id: product.seller_id ?? product.source_snapshot.finder_id, disposal_basis: product.disposal_basis })
    custody.value = publicContent.value = false
    draftFiles.value = []
    editing.value = true
  } catch { await load() }
}
async function save(approve: boolean) {
  if (!selected.value || !await formRef.value?.validate().catch(() => false)) return
  if (approve && (!form.price || Number(form.price) <= 0 || !form.seller_id || !form.disposal_basis.trim() || !custody.value || !publicContent.value)) {
    ElMessage.warning('上架前请填写有效价格、交付负责人及处置依据，并完成两项核查。')
    return
  }
  busy.value = true
  try {
    selected.value = await tradeApi.saveDraft(selected.value.id, { ...form, price: form.price || null, seller_id: form.seller_id ?? null, disposal_basis: form.disposal_basis.trim() || undefined })
    form.disposal_basis = selected.value.disposal_basis
    if (approve) { await tradeApi.approve(selected.value.id); editing.value = false }
    ElMessage.success(approve ? '审核通过，商品已出现在二手市场' : '草稿已保存')
    await load()
  } catch { await load() }
  finally { busy.value = false }
}
function onExceedImages() { ElMessage.warning('最多 9 张图片，请先移除多余的再选。') }
// 后端 change_deadline 只接受「还没进入交易处置」（stage=claiming）或「仍是草稿」（stage=draft）的拾物，
// 其余状态调用必被 409 拒绝，所以按钮直接禁用，避免点出一个一定失败的操作。
const EXTENDABLE_STAGES = ['claiming', 'draft']
function canExtend(record: FoundHistory) { return EXTENDABLE_STAGES.includes(record.circulation.stage) }
function utcDate(value?: string | null): Date | null {
  if (!value) return null
  const parsed = new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + 'Z')
  return Number.isNaN(parsed.getTime()) ? null : parsed
}
/** el-date-picker 的 value-format 是本地时间字符串，这里按本地时区拼出不带时区的日期输入值。 */
function localInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}
function openDeadline(record: FoundHistory) {
  deadlineTarget.value = record
  const current = utcDate(record.circulation.claim_deadline_at) || new Date()
  // 默认给 15 天，管理员可改；后端只接受"未来且晚于当前截止"的时间
  deadlineAt.value = localInput(new Date(current.getTime() + 15 * 24 * 3600 * 1000))
  deadlineReason.value = ''
  deadlineVisible.value = true
}
async function submitDeadline() {
  if (!deadlineTarget.value) return
  if (!deadlineAt.value || !deadlineReason.value.trim()) { ElMessage.warning('请填写新的截止时间与延长原因。'); return }
  const when = new Date(deadlineAt.value)
  if (Number.isNaN(when.getTime()) || when.getTime() <= Date.now()) { ElMessage.warning('新的截止时间必须在未来。'); return }
  savingDeadline.value = true
  try {
    await tradeApi.extendClaimDeadline(deadlineTarget.value.item.id, {
      claim_deadline_at: when.toISOString(), reason: deadlineReason.value.trim(),
    })
    deadlineVisible.value = false
    ElMessage.success('认领期限已延长，拾物仍处于公示中')
    await load()
  } catch { await load() }
  finally { savingDeadline.value = false }
}
// 后端是整组替换，所以这里把当前选择的全部图片一次性提交，成功后清空待选列表。
async function replaceImages() {
  if (!selected.value || !draftFiles.value.length) return
  const files = draftFiles.value.map(file => file.raw).filter((file): file is UploadRawFile => !!file)
  if (!files.length) return
  uploading.value = true
  try {
    const result = await tradeApi.uploadDraftImages(selected.value.id, files)
    selected.value = result.product
    draftFiles.value = []
    ElMessage.success('图片已替换，确认无误后再点「保存并审核上架」')
    await load()
  } catch { await load() }
  finally { uploading.value = false }
}
async function askReason(title: string): Promise<string | null> {
  try { const result = await ElMessageBox.prompt('请填写具体核实结果或操作原因。', title, { inputType: 'textarea', inputValidator: value => !!value?.trim() || '请填写原因', confirmButtonText: '确认', cancelButtonText: '取消' }); return result.value.trim() }
  catch { return null }
}
async function remove(action: 'reject' | 'remove') {
  if (!selected.value) return
  const reason = await askReason(action === 'reject' ? '拒绝转售' : '下架商品并取消待完成订单')
  if (!reason) return
  busy.value = true
  try { await tradeApi.remove(selected.value.id, action, reason); editing.value = false; ElMessage.success('已处理'); await load() }
  catch { await load() }
  finally { busy.value = false }
}
async function resolve(review: OwnershipReview, decision: 'upheld' | 'rejected' | 'return') {
  const reason = await askReason(decision === 'return' ? '确认已经核实并完成实物归还' : decision === 'upheld' ? '认定归属成立并停止未完成交易' : '驳回归属异议')
  if (!reason) return
  busy.value = true
  try {
    if (decision === 'return') await tradeApi.confirmReturn(review.id, reason)
    else await tradeApi.resolve(review.id, decision, reason)
    ElMessage.success('核验结果已保存')
  } catch { error.value = '未完成处理，请根据提示核对状态。' }
  finally { busy.value = false; await load() }
}
onMounted(async () => {
  await load()
  try { users.value = (await adminApi.listUsers({ status: 0, page_size: 100 })).items }
  catch { error.value = '交付负责人列表加载失败，请刷新页面后重试。' }
})
</script>
